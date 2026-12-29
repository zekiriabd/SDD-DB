"""Lecture en détail d'une base jetable, pour comparer une base migrée à la même base créée neuve.

`Base.lire()` compare la structure au schéma neutre ; elle ne voit ni les valeurs par défaut, ni le texte des contrôles, ni
le corps des triggers. Ici, on ne compare que deux bases du même moteur entre elles : le texte brut du catalogue suffit.
"""
from __future__ import annotations

from types import ModuleType

ICI = "current_schema()::regnamespace"
# Première colonne : le nom de l'élément. Les suivantes : tout ce qui doit être pareil.
# PostgreSQL 18 nomme aussi les NOT NULL (contype 'n') : le nom ne suit pas un renommage, et « obligatoire » est lu dans colonne.
REQUETES = {
    "postgresql": {
        "colonne": f"""SELECT c.relname || '.' || a.attname, format_type(a.atttypid, a.atttypmod), a.attnotnull, pg_get_expr(d.adbin, d.adrelid),
            a.attidentity::text, a.attgenerated::text, l.collname::text, col_description(c.oid, a.attnum)
            FROM pg_class c JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
            LEFT JOIN pg_attrdef d ON d.adrelid = c.oid AND d.adnum = a.attnum LEFT JOIN pg_collation l ON l.oid = a.attcollation
            WHERE c.relnamespace = {ICI} AND c.relkind = 'r'""",
        "table": f"SELECT relname, obj_description(oid, 'pg_class') FROM pg_class WHERE relnamespace = {ICI} AND relkind = 'r'",
        "contrainte": f"""SELECT c.relname || '.' || k.conname, pg_get_constraintdef(k.oid), k.convalidated FROM pg_constraint k
            JOIN pg_class c ON c.oid = k.conrelid WHERE c.relnamespace = {ICI} AND k.contype <> 'n'""",
        "index": "SELECT indexname, indexdef FROM pg_indexes WHERE schemaname = current_schema()",
        "trigger": f"""SELECT c.relname || '.' || g.tgname, pg_get_triggerdef(g.oid), g.tgenabled::text FROM pg_trigger g
            JOIN pg_class c ON c.oid = g.tgrelid WHERE c.relnamespace = {ICI} AND NOT g.tgisinternal""",
        "fonction": f"SELECT proname, prosrc, proconfig::text FROM pg_proc WHERE pronamespace = {ICI}",
        "classement": f"SELECT collname, collprovider::text, collisdeterministic FROM pg_collation WHERE collnamespace = {ICI}"},
    "mysql": {
        "colonne": """SELECT CONCAT(TABLE_NAME, '.', COLUMN_NAME), COLUMN_TYPE, IS_NULLABLE, COLUMN_DEFAULT, EXTRA, GENERATION_EXPRESSION,
            COLUMN_COMMENT, COLLATION_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE()""",
        "table": "SELECT TABLE_NAME, TABLE_COMMENT, TABLE_COLLATION, ENGINE FROM information_schema.TABLES WHERE TABLE_SCHEMA = DATABASE()",
        "contrôle": """SELECT CONCAT(t.TABLE_NAME, '.', k.CONSTRAINT_NAME), k.CHECK_CLAUSE, t.ENFORCED FROM information_schema.CHECK_CONSTRAINTS k
            JOIN information_schema.TABLE_CONSTRAINTS t ON t.CONSTRAINT_SCHEMA = k.CONSTRAINT_SCHEMA AND t.CONSTRAINT_NAME = k.CONSTRAINT_NAME
            AND t.CONSTRAINT_TYPE = 'CHECK' WHERE k.CONSTRAINT_SCHEMA = DATABASE()""",
        "index": """SELECT CONCAT(TABLE_NAME, '.', INDEX_NAME), MAX(NON_UNIQUE), GROUP_CONCAT(CONCAT_WS(':', COLUMN_NAME, SUB_PART, EXPRESSION)
            ORDER BY SEQ_IN_INDEX) FROM information_schema.STATISTICS WHERE TABLE_SCHEMA = DATABASE() GROUP BY TABLE_NAME, INDEX_NAME""",
        "clé étrangère": """SELECT CONCAT(r.TABLE_NAME, '.', r.CONSTRAINT_NAME), r.REFERENCED_TABLE_NAME, r.DELETE_RULE, r.UPDATE_RULE,
            (SELECT GROUP_CONCAT(CONCAT(k.COLUMN_NAME, '>', k.REFERENCED_COLUMN_NAME) ORDER BY k.ORDINAL_POSITION)
             FROM information_schema.KEY_COLUMN_USAGE k WHERE k.CONSTRAINT_SCHEMA = r.CONSTRAINT_SCHEMA
             AND k.CONSTRAINT_NAME = r.CONSTRAINT_NAME AND k.TABLE_NAME = r.TABLE_NAME)
            FROM information_schema.REFERENTIAL_CONSTRAINTS r WHERE r.CONSTRAINT_SCHEMA = DATABASE()""",
        "trigger": """SELECT TRIGGER_NAME, EVENT_OBJECT_TABLE, ACTION_TIMING, EVENT_MANIPULATION, ACTION_STATEMENT
            FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA = DATABASE()""",
        "routine": """SELECT ROUTINE_NAME, ROUTINE_TYPE FROM information_schema.ROUTINES WHERE ROUTINE_SCHEMA = DATABASE()
            AND ROUTINE_NAME <> 'sddm_repere'"""},
    "sqlserver": {
        "colonne": """SELECT t.name + '.' + c.name, TYPE_NAME(c.user_type_id), c.max_length, c.precision, c.scale, c.is_nullable, c.is_identity,
            c.collation_name, d.name, d.definition, x.definition, x.is_persisted, CAST(p.value AS nvarchar(4000))
            FROM sys.columns c JOIN sys.tables t ON t.object_id = c.object_id
            LEFT JOIN sys.default_constraints d ON d.parent_object_id = c.object_id AND d.parent_column_id = c.column_id
            LEFT JOIN sys.computed_columns x ON x.object_id = c.object_id AND x.column_id = c.column_id
            LEFT JOIN sys.extended_properties p ON p.major_id = c.object_id AND p.minor_id = c.column_id AND p.name = 'MS_Description' AND p.class = 1""",
        "table": """SELECT t.name, SCHEMA_NAME(t.schema_id), CAST(p.value AS nvarchar(4000)) FROM sys.tables t LEFT JOIN sys.extended_properties p
            ON p.major_id = t.object_id AND p.minor_id = 0 AND p.name = 'MS_Description' AND p.class = 1""",
        "contrôle": """SELECT t.name + '.' + k.name, k.definition, k.is_disabled, k.is_not_trusted FROM sys.check_constraints k
            JOIN sys.tables t ON t.object_id = k.parent_object_id""",
        "index": """SELECT t.name + '.' + i.name, i.is_unique, i.is_primary_key, i.is_unique_constraint, i.filter_definition, i.is_disabled, i.type_desc,
            (SELECT STRING_AGG(CAST(c.name AS nvarchar(max)), ',') WITHIN GROUP (ORDER BY ic.key_ordinal) FROM sys.index_columns ic
             JOIN sys.columns c ON c.object_id = ic.object_id AND c.column_id = ic.column_id WHERE ic.object_id = i.object_id AND ic.index_id = i.index_id)
            FROM sys.indexes i JOIN sys.tables t ON t.object_id = i.object_id WHERE i.name IS NOT NULL""",
        "clé étrangère": """SELECT t.name + '.' + f.name, OBJECT_NAME(f.referenced_object_id), f.delete_referential_action_desc,
            f.update_referential_action_desc, f.is_disabled, f.is_not_trusted,
            (SELECT STRING_AGG(CAST(COL_NAME(k.parent_object_id, k.parent_column_id) + '>' + COL_NAME(k.referenced_object_id, k.referenced_column_id)
             AS nvarchar(max)), ',') WITHIN GROUP (ORDER BY k.constraint_column_id) FROM sys.foreign_key_columns k
             WHERE k.constraint_object_id = f.object_id) FROM sys.foreign_keys f JOIN sys.tables t ON t.object_id = f.parent_object_id""",
        "trigger": """SELECT g.name, OBJECT_NAME(g.parent_id), g.is_disabled, OBJECT_DEFINITION(g.object_id) FROM sys.triggers g
            WHERE g.parent_class = 1""",
        "autre objet": """SELECT o.name, o.type_desc FROM sys.objects o WHERE o.is_ms_shipped = 0
            AND o.type NOT IN ('U','PK','UQ','F','C','D','TR')"""},
}


def photo(d: ModuleType, base) -> dict | None:
    """{"trigger x": [valeurs]} ; None si ce moteur ne sait pas encore être lu en détail."""
    if d.NOM not in REQUETES:
        return None
    out = {}
    for genre, sql in REQUETES[d.NOM].items():
        lignes, e = base.interroger([], sql)
        if e is not None:
            raise RuntimeError(f"catalogue illisible ({genre}) : {e}")
        out |= {f"{genre} {l[0]}": [v.decode() if isinstance(v, bytes) else v for v in l[1:]] for l in lignes}
    return out
