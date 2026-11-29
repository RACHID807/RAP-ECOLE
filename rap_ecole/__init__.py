# Support optionnel de PyMySQL uniquement s'il est installé (sinon SQLite / PostgreSQL)
try:
    import pymysql
    pymysql.install_as_MySQLdb()
except ImportError:
    pass
