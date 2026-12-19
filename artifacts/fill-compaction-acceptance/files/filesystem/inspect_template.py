import docx

doc = docx.Document('Thelbridge_Materials_Acceptance_Record_TEMPLATE.docx')

print("Paragraphs:")
for i, p in enumerate(doc.paragraphs):
    style_name = p.style.name if p.style else 'None'
    print(f"P{i}: style='{style_name}', text='{p.text}'")

print("\nTables:")
for i, table in enumerate(doc.tables):
    print(f"\nTable {i}: {len(table.rows)} rows, {len(table.columns)} cols")
    for r_idx, row in enumerate(table.rows):
        row_str = " | ".join([cell.text.replace('\n', ' ') for cell in row.cells])
        print(f"  R{r_idx}: {row_str}")

