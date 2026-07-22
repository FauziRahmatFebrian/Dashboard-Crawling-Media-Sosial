from fastapi import Request


def parse_datatable_params(request: Request) -> dict:
    qp = request.query_params
    try:
        draw = int(qp.get("draw", 1))
    except ValueError:
        draw = 1
    try:
        start = int(qp.get("start", 0))
    except ValueError:
        start = 0
    try:
        length = int(qp.get("length", 10))
    except ValueError:
        length = 10
    if length <= 0:
        length = 10
    length = min(length, 100)

    search_value = (qp.get("search[value]") or "").strip()
    order_col_index = qp.get("order[0][column]")
    order_dir = (qp.get("order[0][dir]") or "asc").lower()

    return {
        "draw": draw,
        "start": start,
        "length": length,
        "search_value": search_value,
        "order_col_index": int(order_col_index) if order_col_index and order_col_index.isdigit() else None,
        "order_dir": "desc" if order_dir == "desc" else "asc",
    }


def datatable_response(draw: int, records_total: int, records_filtered: int, rows: list) -> dict:
    return {
        "draw": draw,
        "recordsTotal": records_total,
        "recordsFiltered": records_filtered,
        "data": rows,
    }
