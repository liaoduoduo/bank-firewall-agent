"""防火墙配置 Diff：历史快照 VS 当前配置。"""

DIFF_FIELDS = ["source", "destination", "protocol", "port", "action", "description"]


def diff_rules(old_rules: list[dict], new_rules: list[dict]) -> dict:
    """比较两组规则，返回新增/删除/修改。"""
    old_map = {r["id"]: r for r in old_rules}
    new_map = {r["id"]: r for r in new_rules}

    added = [new_map[rid] for rid in new_map if rid not in old_map]
    removed = [old_map[rid] for rid in old_map if rid not in new_map]

    modified = []
    for rid in new_map:
        if rid not in old_map:
            continue
        changes = []
        for field in DIFF_FIELDS:
            old_v, new_v = old_map[rid].get(field), new_map[rid].get(field)
            if old_v != new_v:
                changes.append(
                    {"field": field, "old": old_v, "new": new_v}
                )
        if changes:
            modified.append({"rule_id": rid, "changes": changes})

    return {
        "added": added,
        "removed": removed,
        "modified": modified,
        "summary": {
            "added": len(added),
            "removed": len(removed),
            "modified": len(modified),
        },
    }
