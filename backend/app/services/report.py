"""PDF 报告生成：Jinja2 渲染 HTML → WeasyPrint 转 PDF。"""
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from ..config import settings
from ..models import Report, ScanResult

logger = logging.getLogger(__name__)

TEMPLATE_DIR = Path(__file__).resolve().parent.parent / "templates"

_env = Environment(
    loader=FileSystemLoader(TEMPLATE_DIR),
    autoescape=select_autoescape(["html", "j2"]),
)


def render_html(scan: ScanResult, firewall: dict, baseline_name: str | None) -> str:
    """渲染报告 HTML。"""
    tpl = _env.get_template("report.html.j2")
    items = scan.items or []
    context = {
        "report_id": uuid.uuid4().hex[:12].upper(),
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "scan": {
            "id": scan.id,
            "created_at": scan.created_at.strftime("%Y-%m-%d %H:%M UTC"),
            "baseline_id": scan.baseline_id,
            "baseline_name": baseline_name,
            "document_directory": scan.document_directory,
            "document_version": scan.document_version,
            "summary": scan.summary,
            "config_diff": scan.config_diff,
            "from_snapshot": bool(scan.baseline_id),
            "items": items,
        },
        "firewall": firewall,
        "non_compliant_items": [i for i in items if i["status"] == "NON_COMPLIANT"],
        "insufficient_items": [
            i for i in items if i["status"] == "INSUFFICIENT_EVIDENCE"
        ],
    }
    return tpl.render(**context)


def generate_pdf(scan: ScanResult, firewall: dict, baseline_name: str | None) -> Report:
    """生成 PDF 文件并返回 Report 记录（未入库）。"""
    from weasyprint import HTML  # 延迟导入，启动更快

    html = render_html(scan, firewall, baseline_name)
    report_id = uuid.uuid4().hex[:16]
    file_name = "firewall-compliance-report.pdf"
    file_path = settings.REPORTS_DIR / f"{report_id}-{file_name}"
    HTML(string=html).write_pdf(str(file_path))

    report = Report(
        id=report_id,
        scan_id=scan.id,
        file_name=file_name,
        file_path=str(file_path),
        file_size=file_path.stat().st_size,
    )
    logger.info("PDF 报告已生成: %s (%d bytes)", file_path, report.file_size)
    return report
