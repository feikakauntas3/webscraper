import json

def write_json_report(page_data, filename="report.json"):
    sorted_data=sorted(page_data.values(), key=lambda x: x["url"])
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(page_data, f, indent=2)

    