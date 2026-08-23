import pandas as pd
import sys

xl_path = 'data/ParcelPilot_Assessment_Data.xlsx'
xl = pd.ExcelFile(xl_path)
print("Sheets:", xl.sheet_names)
for sheet in xl.sheet_names:
    df = xl.parse(sheet)
    print(f"\n=== Sheet: {sheet} ({len(df)} rows) ===")
    print("Columns:", df.columns.tolist())
    print(df.head(3).to_string())
    print()
