"""合规扫描 + 基线 + 报告路由。"""
import hashlib
import json
import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import (
    Baseline,
    BaselineDocument,
    BaselineFirewallSnapshot,
    Report,
    ScanResult,
)
from ..services import pandawiki
from ..services.compliance import run_scan
from ..services.diff import diff_rules
from ..services.firewall import FirewallClient
from ..services.report import generate_pdf

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["scan"])

_firewall = FirewallClient()


# ---------- 目录 / 防火墙元数据（供前端下拉选择）----------
@router.get("/directories")
async def list_directories():
    """标准目录列表（示例：网络安全/防火墙）。"""
    standards = await pandawiki.fetch_standards()
    return [
        {
            "directory": standards["directory"],
            "version": standards.get("version", "V1"),
            "source": standards.get("source"),
            "document_count": len(standards.get("documents", [])),
            "clause_count": sum(
                len(
                    d.get("clauses")
                    if d.get("clauses") is not None
                    else pandawiki.parse_clauses(d.get("content", ""))
                )
                for d in standards.get("documents", [])
            ),
        }
    ]


@router.get("/firewalls")
async def list_firewalls():
    """防火墙列表（来自 Firewall MCP）。"""
    fw = await _firewall.get_config()
    rules = await _firewall.get_rules()
    return [
        {
            "firewall_id": fw.get("firewall_id"),
            "name": fw.get("name"),
            "vendor": fw.get("vendor"),
            "model": fw.get("model"),
            "rule_count": len(rules),
        }
    ]


# ---------- 扫描 ----------
class ScanRequest(BaseModel):
    directory: str = "网络安全/防火墙"
    firewall_id: str = "FW-PROD-001"
    baseline_id: str | None = None  # 传入则为历史基线重扫


@router.post("/scan")
async def scan(req: ScanRequest, db: Session = Depends(get_db)):
    """执行合规扫描。

    - 不传 baseline_id：当前标准 + 当前防火墙 → 即时扫描，同时自动创建基线冻结快照；
    - 传 baseline_id：基线冻结的标准快照 + 当前防火墙 → 重扫 + 配置 Diff。
    """
    current_fw = await _firewall.get_snapshot()
    fw_info = current_fw["firewall"]

    if req.baseline_id:
        baseline = db.query(Baseline).filter(Baseline.id == req.baseline_id).first()
        if not baseline:
            raise HTTPException(404, "基线不存在")
        # 关键：标准使用基线冻结的快照，绝不使用当前 PandaWiki 内容
        standards = baseline.document_snapshot
        config_diff = diff_rules(
            baseline.firewall_snapshot.get("firewall", {}).get("rules", []),
            fw_info.get("rules", []),
        )
        baseline_name = baseline.name
        directory = baseline.document_directory
        version = baseline.document_version
    else:
        standards = await pandawiki.fetch_standards(req.directory)
        config_diff = None
        baseline_name = None
        directory = standards["directory"]
        version = standards.get("version", "V1")

    result = run_scan(standards, fw_info)
    scan_id = uuid.uuid4().hex[:16]
    scan = ScanResult(
        id=scan_id,
        baseline_id=req.baseline_id or "",
        firewall_id=fw_info.get("firewall_id", req.firewall_id),
        document_directory=directory,
        document_version=version,
        summary=result["summary"],
        items=result["items"],
        config_diff=config_diff,
    )
    db.add(scan)

    # 即时扫描自动创建基线（冻结标准快照 + 防火墙快照）
    if not req.baseline_id:
        fw_snapshot = {
            "firewall": fw_info,
            "rule_count": len(fw_info.get("rules", [])),
        }
        payload = json.dumps(
            {"standards": standards, "firewall": fw_snapshot},
            ensure_ascii=False, sort_keys=True,
        )
        baseline = Baseline(
            id=uuid.uuid4().hex[:16],
            name=f"{fw_info.get('name', req.firewall_id)} · 自动扫描基线",
            document_directory=directory,
            document_version=version,
            document_snapshot=standards,
            firewall_id=fw_info.get("firewall_id", req.firewall_id),
            firewall_snapshot=fw_snapshot,
            hash=hashlib.sha256(payload.encode()).hexdigest(),
        )
        db.add(baseline)
        db.add_all(_baseline_children(baseline, standards, fw_snapshot))
        scan.baseline_id = baseline.id
        baseline_name = baseline.name

    db.commit()

    # 自动生成 PDF 报告
    report = _make_report(db, scan, fw_info, baseline_name)
    return _scan_response(scan, fw_info, baseline_name, report, config_diff)


@router.get("/scan/{scan_id}")
def get_scan(scan_id: str, db: Session = Depends(get_db)):
    scan = db.query(ScanResult).filter(ScanResult.id == scan_id).first()
    if not scan:
        raise HTTPException(404, "扫描不存在")
    fw = scan.items and {} or {}
    baseline_name = None
    if scan.baseline_id:
        baseline = db.query(Baseline).filter(Baseline.id == scan.baseline_id).first()
        baseline_name = baseline.name if baseline else None
        if baseline:
            fw = baseline.firewall_snapshot.get("firewall", {})
    report = db.query(Report).filter(Report.scan_id == scan.id).first()
    return _scan_response(scan, fw, baseline_name, report, scan.config_diff)


def _baseline_children(baseline: Baseline, standards: dict, fw_snapshot: dict) -> list:
    """展开标准快照与防火墙快照到子表，便于追溯。"""
    children = []
    for doc in standards.get("documents", []):
        children.append(
            BaselineDocument(
                baseline_id=baseline.id,
                doc_id=doc.get("doc_id", ""),
                name=doc.get("name", ""),
                chapter=doc.get("chapter", ""),
                clauses=doc.get("clauses", []),
            )
        )
    fw = fw_snapshot.get("firewall", {})
    children.append(
        BaselineFirewallSnapshot(
            baseline_id=baseline.id,
            firewall_id=fw.get("firewall_id", baseline.firewall_id),
            firewall_name=fw.get("name", ""),
            rule_count=len(fw.get("rules", [])),
            snapshot=fw_snapshot,
        )
    )
    return children


def _make_report(db: Session, scan: ScanResult, fw_info: dict, baseline_name) -> Report:
    """生成并保存 PDF 报告。"""
    try:
        report = generate_pdf(scan, fw_info, baseline_name)
        db.add(report)
        db.commit()
        return report
    except Exception as e:  # noqa: BLE001
        logger.exception("PDF 生成失败")
        return None


def _scan_response(scan, fw_info, baseline_name, report, config_diff) -> dict:
    return {
        "id": scan.id,
        "baseline_id": scan.baseline_id,
        "baseline_name": baseline_name,
        "firewall": {
            **{k: fw_info.get(k, "") for k in ("firewall_id", "name", "vendor", "model", "version")},
            "rule_count": len(fw_info.get("rules", [])) if fw_info.get("rules") else None,
        },
        "document_directory": scan.document_directory,
        "document_version": scan.document_version,
        "summary": scan.summary,
        "items": scan.items,
        "config_diff": config_diff,
        "report_id": report.id if report else None,
        "created_at": scan.created_at.isoformat(),
    }


# ---------- 基线 ----------
class BaselineCreateRequest(BaseModel):
    directory: str = "网络安全/防火墙"
    firewall_id: str = "FW-PROD-001"
    name: str | None = None


@router.post("/baselines")
async def create_baseline(req: BaselineCreateRequest, db: Session = Depends(get_db)):
    """手动创建基线：冻结标准快照 + 防火墙配置快照。"""
    standards = await pandawiki.fetch_standards(req.directory)
    fw_snapshot = await _firewall.get_snapshot()
    payload = json.dumps(
        {"standards": standards, "firewall": fw_snapshot},
        ensure_ascii=False, sort_keys=True,
    )
    fw = fw_snapshot["firewall"]
    baseline = Baseline(
        id=uuid.uuid4().hex[:16],
        name=req.name or f"{fw.get('name', req.firewall_id)} · 手动冻结基线",
        document_directory=standards["directory"],
        document_version=standards.get("version", "V1"),
        document_snapshot=standards,
        firewall_id=fw.get("firewall_id", req.firewall_id),
        firewall_snapshot=fw_snapshot,
        hash=hashlib.sha256(payload.encode()).hexdigest(),
    )
    db.add(baseline)
    db.add_all(_baseline_children(baseline, standards, fw_snapshot))
    db.commit()
    return _baseline_response(baseline, db=db)


@router.get("/baselines")
def list_baselines(db: Session = Depends(get_db)):
    baselines = db.query(Baseline).order_by(Baseline.created_at.desc()).all()
    responses = []
    for index, baseline in enumerate(baselines):
        # 列表按时间倒序：下一条是当前基线创建前的上一份历史基线
        previous = baselines[index + 1] if index + 1 < len(baselines) else None
        responses.append(_baseline_response(baseline, previous=previous, db=db))
    return responses


@router.get("/baselines/{baseline_id}")
def get_baseline(baseline_id: str, db: Session = Depends(get_db)):
    baseline = db.query(Baseline).filter(Baseline.id == baseline_id).first()
    if not baseline:
        raise HTTPException(404, "基线不存在")
    previous = (
        db.query(Baseline)
        .filter(Baseline.created_at < baseline.created_at)
        .order_by(Baseline.created_at.desc())
        .first()
    )
    return _baseline_response(baseline, detail=True, previous=previous, db=db)


@router.post("/baselines/{baseline_id}/scan")
async def rescan_baseline(baseline_id: str, db: Session = Depends(get_db)):
    """历史基线重扫：冻结标准快照 + 当前防火墙 → Diff → 重新扫描。"""
    return await scan(ScanRequest(baseline_id=baseline_id), db)


def _display_standard_version(version: str) -> str:
    """把内部版本枚举转成人类可读文案。"""
    if not version or version.lower() == "live":
        return "创建时的知识库最新内容"
    return version


def _snapshot_documents(snapshot: dict) -> list[dict]:
    """规范化标准快照，确保 PandaWiki HTML 文档也能展示具体条款。"""
    documents = []
    for doc in snapshot.get("documents", []):
        clauses = doc.get("clauses")
        if clauses is None:
            clauses = pandawiki.parse_clauses(doc.get("content", ""))
        documents.append(
            {
                "doc_id": doc.get("doc_id", ""),
                "name": doc.get("name", "未命名标准"),
                "chapter": doc.get("chapter") or "标准正文",
                "clauses": [
                    {"clause_id": c.get("clause_id", ""), "content": c.get("content", "")}
                    for c in clauses
                ],
            }
        )
    return documents


def _baseline_response(
    b: Baseline,
    detail: bool = False,
    previous: Baseline | None = None,
    db: Session | None = None,
) -> dict:
    fw = b.firewall_snapshot.get("firewall", {})
    rules = fw.get("rules", [])
    documents = _snapshot_documents(b.document_snapshot)
    clause_count = sum(len(doc["clauses"]) for doc in documents)
    previous_diff = None
    if previous:
        previous_rules = previous.firewall_snapshot.get("firewall", {}).get("rules", [])
        previous_diff = diff_rules(previous_rules, rules)
        previous_diff["previous_baseline_id"] = previous.id
        previous_diff["previous_created_at"] = previous.created_at.isoformat()
        previous_diff["same_standard_hash"] = (
            hashlib.sha256(
                json.dumps(previous.document_snapshot, ensure_ascii=False, sort_keys=True).encode()
            ).hexdigest()
            == hashlib.sha256(
                json.dumps(b.document_snapshot, ensure_ascii=False, sort_keys=True).encode()
            ).hexdigest()
        )
    latest_scan = None
    if db is not None:
        scan_row = (
            db.query(ScanResult)
            .filter(ScanResult.baseline_id == b.id)
            .order_by(ScanResult.created_at.desc())
            .first()
        )
        if scan_row:
            latest_scan = {
                "scan_id": scan_row.id,
                "summary": scan_row.summary,
                "created_at": scan_row.created_at.isoformat(),
            }
    resp = {
        "id": b.id,
        "name": b.name,
        "display_name": f"{fw.get('name', b.firewall_id)} · {b.created_at.strftime('%Y-%m-%d %H:%M')}",
        "document_directory": b.document_directory,
        "document_version": b.document_version,
        "document_version_label": _display_standard_version(b.document_version),
        "standard_source_label": "PandaWiki 冻结快照" if b.document_snapshot.get("source") == "pandawiki" else "本地标准冻结快照",
        "document_count": len(documents),
        "clause_count": clause_count,
        "firewall_id": b.firewall_id,
        "firewall_name": fw.get("name", ""),
        "firewall_vendor": fw.get("vendor", ""),
        "firewall_model": fw.get("model", ""),
        "firewall_version": fw.get("version", ""),
        "rule_count": len(rules),
        "hash": b.hash,
        "hash_short": b.hash[:12],
        "created_at": b.created_at.isoformat(),
        "previous_diff": previous_diff,
        "latest_scan": latest_scan,
    }
    if detail:
        resp["document_snapshot"] = {
            **b.document_snapshot,
            "documents": documents,
        }
        resp["firewall_snapshot"] = b.firewall_snapshot
    return resp


# ---------- 报告 ----------
@router.get("/reports/{report_id}")
def get_report(report_id: str, db: Session = Depends(get_db)):
    report = db.query(Report).filter(Report.id == report_id).first()
    if not report:
        raise HTTPException(404, "报告不存在")
    return {
        "id": report.id,
        "scan_id": report.scan_id,
        "file_name": report.file_name,
        "file_size": report.file_size,
        "created_at": report.created_at.isoformat(),
    }


@router.get("/reports/{report_id}/download")
def download_report(report_id: str, db: Session = Depends(get_db)):
    report = db.query(Report).filter(Report.id == report_id).first()
    if not report:
        raise HTTPException(404, "报告不存在")
    return FileResponse(
        report.file_path,
        filename="firewall-compliance-report.pdf",
        media_type="application/pdf",
    )
