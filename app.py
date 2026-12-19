def save_dataset(df, name, category, source_type, source_name):
    """Save EVERY row, EVERY column as-is. No filtering."""
    clean = []
    for _, row in df.iterrows():
        d = {}
        for col in df.columns:
            try:
                v = row[col]
                if pd.isna(v):
                    d[str(col)] = ''
                elif isinstance(v, (int, float)):
                    d[str(col)] = v if not pd.isna(v) else ''
                else:
                    d[str(col)] = str(v)
            except Exception:
                d[str(col)] = str(row[col])
        clean.append(d)

    cols_json = json.dumps([str(c) for c in df.columns], ensure_ascii=False)
    data_json = json.dumps(clean, ensure_ascii=False, default=str)

    c = db()
    cur = c.cursor()   # ✅ cursor එකක් ගන්නවා
    cur.execute("""INSERT INTO datasets
        (name, category, source_type, source_name, columns, row_count, data, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (name, category, source_type, source_name,
         cols_json, len(clean), data_json, datetime.now().isoformat()))
    c.commit()
    new_id = cur.lastrowid   # ✅ cursor එකෙන් lastrowid ගන්නවා
    cur.close()
    c.close()
    return new_id