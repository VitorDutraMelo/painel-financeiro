import csv
import io
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Literal
from xml.sax.saxutils import escape

from fastapi import APIRouter, Response
from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.charts.lineplots import LinePlot
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select

from .. import finance as f
from ..brokers import NAMES
from ..config import get_settings
from ..models import Trade, User
from ..security import CurrentAuth, Db, fail, rate_limit
from ..services import brl, tz_of
from .data import WARNING, Chosen, Filter, Period, duration_of, performance, result_of

router = APIRouter(prefix="/api", tags=["relatórios"])
AMBER, GREEN, RED = colors.HexColor("#B45309"), colors.HexColor("#15803D"), colors.HexColor("#B91C1C")
LINE = colors.HexColor("#D4D4D8")
PDF_ROWS = 2_000
TYPES = {"binary-option": "Binária", "turbo-option": "Turbo", "digital-option": "Digital",
         "blitz-option": "Blitz", "forex": "Forex", "cfd": "CFD", "crypto": "Cripto",
         "fx-option": "FX Options", "marginal-forex": "Forex (margem)",
         "marginal-cfd": "CFD (margem)", "marginal-crypto": "Cripto (margem)"}
RESULTS = {"open": "Aberta", "win": "Ganho", "loss": "Perda", "draw": "Empate"}
HEAD = ["Corretora", "ID", "Abertura", "Encerramento", "Ativo", "Tipo", "Direção", "Investido", "Retorno",
        "Resultado líquido", "Taxas", "Duração (s)", "Status", "Mercado", "Moeda"]
GROUPS = {"day": "Dia", "week": "Semana", "month": "Mês", "year": "Ano"}
MIME = {"csv": "text/csv; charset=utf-8", "pdf": "application/pdf",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}


def trade_row(t: Trade, user: User) -> list:
    tz = tz_of(user)

    def local(d: datetime | None):
        return d.astimezone(tz).replace(tzinfo=None, microsecond=0) if d else None

    return [NAMES[t.broker], t.external_id, local(t.opened_at), local(t.closed_at), t.asset,
            TYPES.get(t.instrument_type, t.instrument_type),
            {"up": "Alta", "down": "Baixa"}.get(t.direction, ""),
            f.num(t.invested), f.num(t.returned), f.num(t.net_pnl), f.num(t.fees),
            duration_of(t), RESULTS[result_of(t)],
            {True: "OTC", False: "Regular"}.get(t.is_otc, "Não informado"), t.currency]


def safe(value):
    """Impede que texto vire fórmula ao abrir em planilhas."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def write_csv(sections: list[list[list]]) -> bytes:
    def cell(v):
        if v is None:
            return ""
        if isinstance(v, float):
            return f"{v:.2f}".replace(".", ",")
        return safe(v)

    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    for i, rows in enumerate(sections):
        if i:
            w.writerow([])
        w.writerows([[cell(v) for v in row] for row in rows])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def add_sheet(wb: Workbook, title: str, rows: list[list], width: int = 18):
    ws = wb.create_sheet(title)
    for r in rows:
        ws.append([safe(v) for v in r])
    for c in ws[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="B45309")
    for i in range(1, len(rows[0]) + 1):
        ws.column_dimensions[get_column_letter(i)].width = width
    for row in ws.iter_rows(min_row=2):
        for c in row:
            if isinstance(c.value, float):
                c.number_format = "#,##0.00"
    ws.freeze_panes = "A2"
    return ws


def save(wb: Workbook) -> bytes:
    del wb["Sheet"]
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def attachment(content: bytes, fmt: str, name: str) -> Response:
    return Response(content, media_type=MIME[fmt],
                    headers={"Content-Disposition": f'attachment; filename="{name}.{fmt}"'})


def fetch(db, query) -> list[Trade]:
    limit = get_settings().max_export_rows
    rows = db.scalars(query.limit(limit + 1)).all()
    if len(rows) > limit:
        raise fail(413, "too_many", f"Mais de {limit} operações. Escolha um período menor.")
    return rows


@router.get("/export/trades")
def export_trades(auth: CurrentAuth, flt: Filter, db: Db, format: Literal["csv", "xlsx"] = "csv"):
    rate_limit(db, "export", str(auth.user.id), 30, 10)
    rows = [HEAD] + [trade_row(t, auth.user) for t in fetch(db, flt.ordered)]
    if format == "csv":
        return attachment(write_csv([rows]), "csv", "operacoes")
    wb = Workbook()
    add_sheet(wb, "Operações", rows)
    return attachment(save(wb), "xlsx", "operacoes")


def indicators(p: dict, cur: str) -> list[tuple[str, str]]:
    s = p["summary"]

    def money(v):
        return "—" if v is None else brl(Decimal(str(v)), cur)

    def dec(v, suffix=""):
        return "—" if v is None else f"{v:.2f}{suffix}".replace(".", ",")

    return [
        ("Resultado líquido", money(s["net"])), ("Lucro bruto", money(s["gross_profit"])),
        ("Perda bruta", money(s["gross_loss"])), ("Rentabilidade", dec(s["return_pct"], "%")),
        ("Taxa de acerto", dec(s["win_rate"], "%")), ("Operações", str(s["trades"])),
        ("Ganhos / perdas / empates", f"{s['wins']} / {s['losses']} / {s['draws']}"),
        ("Profit factor", dec(s["profit_factor"])),
        ("Expectativa por operação", money(s["expectancy"])),
        ("Drawdown máximo", f"{money(s['max_drawdown'])} ({dec(s['max_drawdown_pct'], '%')})"),
        ("Maior sequência de ganhos", str(s["win_streak"])),
        ("Maior sequência de perdas", str(s["loss_streak"])),
        ("Valor médio por operação", money(s["avg_invested"])),
        ("Depósitos registrados", money(p["flows"]["deposits"])),
        ("Retiradas registradas", money(p["flows"]["withdrawals"])),
    ]


def group_start(d: date, by: str) -> date:
    return {"day": d, "week": f.week_start(d), "month": d.replace(day=1),
            "year": date(d.year, 1, 1)}[by]


def group_label(d: date, by: str) -> str:
    return {"day": f"{d:%d/%m/%Y}", "week": f"Semana de {d:%d/%m/%Y}", "month": f"{d:%m/%Y}",
            "year": f"{d:%Y}"}[by]


@router.get("/reports")
def report(auth: CurrentAuth, scope: Chosen, db: Db, rng: Period,
           format: Literal["pdf", "csv", "xlsx"] = "pdf",
           by: Literal["day", "week", "month", "year"] = "day"):
    rate_limit(db, "export", str(auth.user.id), 30, 10)
    p = performance(db, scope, rng)
    cur = scope.currency or ""
    tz = tz_of(auth.user)
    q = select(Trade).where(scope.of(Trade), Trade.status == "closed")
    if rng.start:
        q = q.where(Trade.closed_at >= f.day_start(rng.start, tz))
    if rng.end:
        q = q.where(Trade.closed_at < f.day_start(rng.end + timedelta(days=1), tz))
    rows = [trade_row(t, auth.user) for t in fetch(db, q.order_by(Trade.closed_at.desc(), Trade.id))]
    groups = sorted(f.breakdown(p["trades"], lambda t: group_start(t.closed_at.date(), by)),
                    key=lambda r: r["key"])
    table = [[GROUPS[by], "Operações", "Ganhos", "Perdas", "Empates", "Acerto (%)",
              "Resultado líquido"]]
    table += [[group_label(g["key"], by), g["trades"], g["wins"], g["losses"], g["draws"],
               g["win_rate"], g["net"]] for g in groups]
    kpis = indicators(p, cur)
    r = p["range"]
    span = f"{r['start']:%d/%m/%Y} a {r['end']:%d/%m/%Y}" if r["start"] else "Todo o histórico"
    name = f"relatorio-{r['end']}"
    # O cabeçalho diz de onde vêm os números e, com duas moedas, por qual taxa foram somados.
    about = [["Corretora", " + ".join(NAMES[c.broker] for c in scope.conns) or "—"], ["Moeda", cur or "—"]]
    about += [["Câmbio", f"1 {q['from']} = {q['rate']:.4f} {q['to']}".replace(".", ",") +
               f", taxa de {q['date']} para todo o período. {q['source']}"] for q in scope.fx]
    if format == "csv":
        content = write_csv([[["Relatório financeiro", span], *about, ["Aviso", WARNING]],
                             [["Indicador", "Valor"], *map(list, kpis)], table, [HEAD, *rows]])
    elif format == "xlsx":
        content = build_xlsx(p, kpis, table, rows, span, about)
    else:
        content = build_pdf(p, kpis, table, rows, span, about)
    return attachment(content, format, name)


def build_xlsx(p, kpis, table, rows, span, about) -> bytes:
    wb = Workbook()
    add_sheet(wb, "Indicadores", [["Indicador", "Valor"], ["Período", span], *about, *map(list, kpis),
                                  ["Aviso", WARNING]], 34)
    ws = add_sheet(wb, "Resumo", table)
    days = add_sheet(wb, "Acumulado", [["Data", "Resultado", "Acumulado"]] + [
        [f"{d['date']:%d/%m/%Y}", d["net"], d["cumulative"]] for d in p["days"]])
    if p["days"]:
        for sheet, chart, title, col, size, anchor in (
                (ws, BarChart(), "Resultado", 7, len(table), "I2"),
                (days, LineChart(), "Resultado acumulado", 3, len(p["days"]) + 1, "E2")):
            chart.title, chart.legend, chart.height, chart.width = title, None, 8, 18
            chart.add_data(Reference(sheet, min_col=col, min_row=2, max_row=size))
            chart.set_categories(Reference(sheet, min_col=1, min_row=2, max_row=size))
            sheet.add_chart(chart, anchor)
    add_sheet(wb, "Operações", [HEAD, *rows])
    return save(wb)


def build_pdf(p, kpis, table, rows, span, about) -> bytes:
    buf = io.BytesIO()
    title = f"{get_settings().app_name} — Relatório financeiro"
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=32, rightMargin=32,
                            topMargin=32, bottomMargin=32, title=title)
    st = getSampleStyleSheet()
    half = (len(kpis) + 1) // 2
    pairs = [[*kpis[i], *(kpis[i + half] if i + half < len(kpis) else ("", ""))]
             for i in range(half)]
    story = [
        Paragraph(escape(title), st["Title"]),
        Paragraph(escape(" · ".join(f"{k}: {v}" for k, v in [("Período", span), *about])), st["Normal"]),
        Spacer(1, 10),
        Table(pairs, colWidths=[170, 200, 170, 200], style=[
            ("FONTSIZE", (0, 0), (-1, -1), 9), ("FONTNAME", (1, 0), (1, -1), "Helvetica-Bold"),
            ("FONTNAME", (3, 0), (3, -1), "Helvetica-Bold"),
            ("LINEBELOW", (0, 0), (-1, -1), 0.25, LINE)]),
        Spacer(1, 12)]
    if p["days"]:
        story += [Paragraph("Resultado por período (barras) e resultado acumulado (linha)",
                            st["Heading3"]), charts(table, p["days"])]
    else:
        story.append(Paragraph("Nenhuma operação encerrada no período.", st["Normal"]))
    story += [Spacer(1, 8), Paragraph("Resumo", st["Heading3"]), styled(table, 6)]
    if rows:
        cols = (0, 1, 3, 4, 5, 6, 7, 8, 9, 12, 14)
        story += [Spacer(1, 12), Paragraph("Histórico de operações", st["Heading3"]),
                  styled([[r[c] for c in cols] for r in [HEAD, *rows[:PDF_ROWS]]], 8)]
        if len(rows) > PDF_ROWS:
            story.append(Paragraph(f"Mostrando as {PDF_ROWS} operações mais recentes de {len(rows)}. "
                                   "Use CSV ou Excel para a lista completa.", st["Normal"]))
    story += [Spacer(1, 10), Paragraph(WARNING, st["Italic"])]
    doc.build(story)
    return buf.getvalue()


def styled(data: list[list], net_col: int) -> Table:
    def show(v):
        if v is None:
            return ""
        if isinstance(v, float):
            return brl(Decimal(str(v)), None)
        return f"{v:%d/%m/%Y %H:%M}" if isinstance(v, datetime) else str(v)[:28]

    style = [("FONTSIZE", (0, 0), (-1, -1), 8), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
             ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#27272A")),
             ("LINEBELOW", (0, 0), (-1, -1), 0.25, LINE)]
    style += [("TEXTCOLOR", (net_col, i), (net_col, i), GREEN if r[net_col] > 0 else RED)
              for i, r in enumerate(data[1:], 1) if r[net_col]]
    return Table([data[0]] + [[show(v) for v in r] for r in data[1:]], repeatRows=1,
                 style=TableStyle(style), hAlign="LEFT")


def charts(table, days) -> Drawing:
    d, nets = Drawing(770, 170), [r[6] for r in table[1:]][-60:]
    bars = VerticalBarChart()
    bars.x, bars.y, bars.width, bars.height = 45, 20, 320, 135
    bars.data = [nets]
    bars.categoryAxis.labels.visible = False
    bars.valueAxis.valueMin, bars.valueAxis.valueMax = min(0, *nets), max(0, *nets) or 1
    for i, v in enumerate(nets):
        bars.bars[(0, i)].fillColor = GREEN if v >= 0 else RED
        bars.bars[(0, i)].strokeColor = None
    line = LinePlot()
    line.x, line.y, line.width, line.height = 430, 20, 320, 135
    line.data = [[(0, 0.0)] + [(i, x["cumulative"]) for i, x in enumerate(days, 1)]]
    line.lines[0].strokeColor, line.lines[0].strokeWidth = AMBER, 1.6
    line.xValueAxis.labels.visible = False
    bars.valueAxis.labels.fontSize = line.yValueAxis.labels.fontSize = 7
    d.add(bars)
    d.add(line)
    return d
