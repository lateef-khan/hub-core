---
name: excel-and-charts
description: Make an Excel workbook with formatted sheets and native charts, or a PNG chart, from data. Use for any request for a spreadsheet, a report file or a chart.
---

# Excel files and charts

Work in `~/scratch`, save the finished file in `~/outputs`, as `AGENTS.md` says.

## An Excel file with a native chart

XlsxWriter makes new workbooks and charts that stay editable in Excel. Use pandas to hold the data.

```python
import pandas as pd

rows = pd.DataFrame({"Month": ["Jan", "Feb", "Mar"], "Sales": [120, 150, 90]})
path = "/home/user/outputs/2026-10-25-sales.xlsx"

with pd.ExcelWriter(path, engine="xlsxwriter") as writer:
    rows.to_excel(writer, sheet_name="Sales", index=False)
    book, sheet = writer.book, writer.sheets["Sales"]
    sheet.set_column("A:B", 14)
    sheet.freeze_panes(1, 0)
    chart = book.add_chart({"type": "column"})
    chart.add_series({
        "name": "Sales",
        "categories": ["Sales", 1, 0, len(rows), 0],
        "values": ["Sales", 1, 1, len(rows), 1],
    })
    chart.set_title({"name": "Sales by month"})
    sheet.insert_chart("D2", chart)
```

## Changing an Excel file that exists

openpyxl reads and edits a workbook. It keeps the cell formatting but drops charts it did not make,
so make the changes in a copy and say so when the file has charts.

```python
from openpyxl import load_workbook

book = load_workbook("/home/user/scratch/input.xlsx")
book["Sales"]["E1"] = "Checked"
book.save("/home/user/outputs/2026-10-25-sales-checked.xlsx")
```

## A PNG chart

```python
import matplotlib.pyplot as plt

figure, axes = plt.subplots(figsize=(8, 4.5))
axes.bar(["Jan", "Feb", "Mar"], [120, 150, 90])
axes.set_title("Sales by month")
figure.tight_layout()
figure.savefig("/home/user/outputs/2026-10-25-sales.png", dpi=150)
```

## Checks before you answer

- Open the file again and read back the sheet names and the row counts.
- A PNG should be under 2 MB. Lower `dpi` if it is not.
