"""Compare bibliography extraction reports before searching the databases."""


def quality(report, normalize):
    references = report["references"]
    count = len(references)
    half = count // 2
    # Часто дублируется список библиографии из-за ее повтора в статье на другом языке
    pairs = list(zip(references[:half], references[half:]))
    repeated_block = (
        count % 2 == 0 and half >= 4
        and all(a["year"] is not None and a["year"] == b["year"] for a, b in pairs)
        and sum(bool(a["title"]) and bool(b["title"])
                and normalize(a["title"]) == normalize(b["title"])
                for a, b in pairs) >= max(3, (half + 1) // 2)
    )
    inspected = references[:half] if repeated_block else references
    return {
        "references": count,
        "searchable": sum(bool(r["title"] or r["doi"]) for r in inspected),
        "complete": sum(bool(r["title"] and r["year"] and r["author_surnames"])
                        for r in inspected),
        "suspected_repeated_entries": half if repeated_block else 0,
    }


def select_extraction(local, grobid, normalize):
    reports = {"pdfplumber": local, "grobid": grobid}
    scores = {name: quality(report, normalize) for name, report in reports.items()}

    def rank(name):
        score = scores[name]
        return (score["complete"], score["searchable"],
                -score["suspected_repeated_entries"], name == "grobid")

    selected = max(reports, key=rank)
    return reports[selected], {
        "selected": selected,
        "ranking": ["complete", "searchable", "fewer_suspected_repeated_entries", "grobid_if_tied"],
        "scores": scores,
        "reports": reports,
    }
