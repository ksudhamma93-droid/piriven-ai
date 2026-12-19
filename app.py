c = db()
cur = c.cursor()
cur.execute("""INSERT INTO datasets
    (name, category, source_type, source_name, columns, row_count, data, created_at)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
    (name, category, source_type, source_name,
     cols_json, len(clean), data_json, datetime.now().isoformat()))
c.commit()
new_id = cur.lastrowid
cur.close()
c.close()
return new_id