import json
import os
from urllib.parse import quote_plus

import psycopg2
from psycopg2 import sql
from superset import db, security_manager
from superset.app import create_app

TITLE = "ДЗ3 — активность авторов"
SLUG = "hw3-content-authors"
METRICS = [
    ("posts", "Посты", "SUM(post_count)", ",.0f"),
    ("words", "Слова", "SUM(total_words)", ",.0f"),
    ("avg_words_per_post", "Средняя длина поста", "SUM(total_words) / NULLIF(SUM(post_count), 0)", ",.2f"),
]


def prepare_reader():
    conn = psycopg2.connect(
        host="postgres",
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
    )
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1 FROM pg_roles WHERE rolname = 'bi_reader'")
                if cur.fetchone() is None:
                    cur.execute("CREATE ROLE bi_reader LOGIN")
                cur.execute("ALTER ROLE bi_reader PASSWORD %s", (os.environ["BI_READER_PASSWORD"],))
                cur.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO bi_reader").format(
                    sql.Identifier(os.environ["POSTGRES_DB"])
                ))
                cur.execute("GRANT USAGE ON SCHEMA dm TO bi_reader")
                cur.execute("GRANT SELECT ON ALL TABLES IN SCHEMA dm TO bi_reader")
                cur.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA dm GRANT SELECT ON TABLES TO bi_reader")
    finally:
        conn.close()


def main():
    prepare_reader()
    app = create_app()
    with app.app_context():
        from superset.connectors.sqla.models import SqlaTable, SqlMetric
        from superset.models.core import Database
        from superset.models.dashboard import Dashboard
        from superset.models.slice import Slice

        admin = security_manager.find_user(username=os.environ["SUPERSET_ADMIN_USERNAME"])
        if not admin:
            raise RuntimeError("Сначала выполните инициализацию Superset")

        database = db.session.query(Database).filter_by(database_name="ДЗ3 — PostgreSQL").one_or_none()
        if database is None:
            database = Database(database_name="ДЗ3 — PostgreSQL", expose_in_sqllab=True)
            db.session.add(database)
        database.sqlalchemy_uri = (
            "postgresql+psycopg2://bi_reader:"
            + quote_plus(os.environ["BI_READER_PASSWORD"])
            + "@postgres:5432/"
            + quote_plus(os.environ["POSTGRES_DB"])
        )
        db.session.flush()

        dataset = db.session.query(SqlaTable).filter_by(
            database_id=database.id, schema="dm", table_name="user_post_stats"
        ).one_or_none()
        if dataset is None:
            dataset = SqlaTable(
                database=database,
                schema="dm",
                table_name="user_post_stats",
                owners=[admin],
            )
            db.session.add(dataset)
            db.session.flush()
        dataset.fetch_metadata()
        dataset.description = "Одна строка на автора текущего среза. Среднее считается по сумме слов и сумме постов."
        for name, label, expression, fmt in METRICS:
            metric = next((item for item in dataset.metrics if item.metric_name == name), None)
            if metric is None:
                metric = SqlMetric(metric_name=name, table=dataset)
                db.session.add(metric)
            metric.verbose_name = label
            metric.expression = expression
            metric.d3format = fmt
        db.session.flush()

        common = {
            "datasource": f"{dataset.id}__table",
            "time_range": "No filter",
            "adhoc_filters": [],
            "row_limit": 1000,
        }
        specs = [
            ("Всего постов", "big_number_total", {
                "metric": "posts", "y_axis_format": ",.0f", "header_font_size": 0.5,
            }),
            ("Средняя длина поста", "big_number_total", {
                "metric": "avg_words_per_post", "y_axis_format": ",.2f", "header_font_size": 0.5,
            }),
            ("Посты по авторам", "echarts_timeseries_bar", {
                "metrics": ["posts"], "x_axis": "user_id", "groupby": [], "order_desc": True,
                "y_axis_format": ",.0f", "x_axis_title": "ID автора", "y_axis_title": "Посты",
                "show_legend": False, "rich_tooltip": True,
            }),
            ("Средняя длина по авторам", "echarts_timeseries_bar", {
                "metrics": ["avg_words_per_post"], "x_axis": "user_id", "groupby": [], "order_desc": True,
                "y_axis_format": ",.2f", "x_axis_title": "ID автора", "y_axis_title": "Слов на пост",
                "show_legend": False, "rich_tooltip": True,
            }),
            ("Детализация по авторам", "table", {
                "query_mode": "raw", "groupby": [], "all_columns": [
                    "user_id", "post_count", "total_words", "total_title_chars", "latest_batch_id",
                ], "order_by_cols": [["post_count", False]], "server_pagination": False,
                "page_length": 10, "show_cell_bars": False,
            }),
        ]
        charts = []
        for name, kind, options in specs:
            chart = db.session.query(Slice).filter_by(
                slice_name=name, datasource_id=dataset.id, datasource_type="table"
            ).first()
            if chart is None:
                chart = Slice(
                    slice_name=name,
                    datasource_id=dataset.id,
                    datasource_type="table",
                    owners=[admin],
                )
                db.session.add(chart)
            chart.viz_type = kind
            chart.description = "Источник: dm.user_post_stats."
            chart.params = json.dumps({**common, "viz_type": kind, **options}, ensure_ascii=False)
            db.session.flush()
            charts.append(chart)

        positions = {
            "DASHBOARD_VERSION_KEY": "v2",
            "ROOT_ID": {"id": "ROOT_ID", "type": "ROOT", "children": ["GRID_ID"]},
            "GRID_ID": {"id": "GRID_ID", "type": "GRID", "children": ["ROW-1", "ROW-2", "ROW-3"], "parents": ["ROOT_ID"]},
            "HEADER_ID": {"id": "HEADER_ID", "type": "HEADER", "meta": {"text": TITLE}},
        }
        rows = [(1, charts[:2], 6, 20), (2, charts[2:4], 6, 42), (3, charts[4:], 12, 45)]
        for row, row_charts, width, height in rows:
            row_id = f"ROW-{row}"
            ids = [f"CHART-{chart.id}" for chart in row_charts]
            positions[row_id] = {
                "id": row_id, "type": "ROW", "children": ids,
                "parents": ["ROOT_ID", "GRID_ID"], "meta": {"background": "BACKGROUND_TRANSPARENT"},
            }
            for chart, chart_id in zip(row_charts, ids):
                positions[chart_id] = {
                    "id": chart_id, "type": "CHART", "children": [],
                    "parents": ["ROOT_ID", "GRID_ID", row_id],
                    "meta": {
                        "chartId": chart.id, "sliceName": chart.slice_name,
                        "uuid": str(chart.uuid), "width": width, "height": height,
                    },
                }

        filters = [{
            "id": "NATIVE_FILTER-user",
            "name": "Автор",
            "filterType": "filter_select",
            "targets": [{"datasetId": dataset.id, "column": {"name": "user_id"}}],
            "scope": {"rootPath": ["ROOT_ID"], "excluded": []},
            "cascadeParentIds": [],
            "controlValues": {
                "multiSelect": False, "enableEmptyFilter": False,
                "defaultToFirstItem": False, "searchAllOptions": False,
            },
            "defaultDataMask": {
                "extraFormData": {"filters": [{"col": "user_id", "op": "IN", "val": [1]}]},
                "filterState": {"value": [1], "label": "1"},
                "ownState": {},
            },
            "type": "NATIVE_FILTER",
        }]
        dashboard = db.session.query(Dashboard).filter_by(slug=SLUG).one_or_none()
        if dashboard is None:
            dashboard = Dashboard(dashboard_title=TITLE, slug=SLUG, owners=[admin])
            db.session.add(dashboard)
        dashboard.dashboard_title = TITLE
        dashboard.published = True
        dashboard.slices = charts
        dashboard.position_json = json.dumps(positions, ensure_ascii=False)
        dashboard.json_metadata = json.dumps({
            "native_filter_configuration": filters,
            "color_scheme": "supersetColors",
            "refresh_frequency": 0,
            "show_native_filters": True,
            "filter_scopes": {},
        }, ensure_ascii=False)
        db.session.commit()
        print(f"ГОТОВО: /superset/dashboard/{SLUG}/; dataset={dataset.id}; 5 карточек и фильтр user_id=1")


if __name__ == "__main__":
    main()
