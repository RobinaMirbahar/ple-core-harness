import docx

doc = docx.Document('Thelbridge_Materials_Acceptance_Record_TEMPLATE.docx')

for i, p in enumerate(doc.paragraphs):
    runs_info = []
    for r in p.runs:
        runs_info.append(f"'{r.text}'(b={r.bold}, i={r.italic}, font={r.font.name}, sz={r.font.size})")
    print(f"P{i} [align={p.alignment}]: {' '.join(runs_info)}")

