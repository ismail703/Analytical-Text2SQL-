import os

import altair as alt
import pandas as pd
import requests
import streamlit as st

API_URL = os.getenv("BACKEND_URL", "http://localhost:8000").rstrip("/")
# shortcut: fixed request timeout; raise it if a slow model needs longer multi-task runs.
TIMEOUT = 180
VIEW_LABELS = {
    "table": "Table",
    "line": "Line",
    "bar": "Bar",
    "horizontal_bar": "Horizontal bar",
    "pie": "Pie",
    "scatter": "Scatter",
    "kpi": "KPI card",
}

st.set_page_config(page_title="Dispensary Ledger", page_icon="✚", layout="wide", initial_sidebar_state="expanded")


def apply_theme(theme: str):
    dark = theme == "Dark"
    tokens = {
        "bg": "#17221d" if dark else "#f5f7f3",
        "surface": "#202e27" if dark else "#ffffff",
        "surface_alt": "#293931" if dark else "#eaf0e9",
        "text": "#edf3ee" if dark else "#20342a",
        "muted": "#a6b5aa" if dark else "#627268",
        "border": "#3c5145" if dark else "#d8e1d8",
        "accent": "#8ac39b" if dark else "#356d4c",
        "accent_text": "#14251b" if dark else "#ffffff",
        "warning": "#e6c47c" if dark else "#80631c",
    }
    st.markdown(f"""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;500&display=swap');
    :root {{ --ledger-bg:{tokens['bg']}; --ledger-surface:{tokens['surface']}; --ledger-alt:{tokens['surface_alt']}; --ledger-text:{tokens['text']}; --ledger-muted:{tokens['muted']}; --ledger-border:{tokens['border']}; --ledger-accent:{tokens['accent']}; --ledger-accent-text:{tokens['accent_text']}; --ledger-warning:{tokens['warning']}; }}
    html, body, [class*="css"] {{ font-family:'DM Sans', sans-serif; }}
    .stApp {{ background:var(--ledger-bg); color:var(--ledger-text); }}
    [data-testid="stHeader"] {{ background:transparent; }}
    [data-testid="stSidebar"] {{ background:var(--ledger-surface); border-right:1px solid var(--ledger-border); }}
    [data-testid="stSidebar"] > div {{ padding-top:1.4rem; }}
    .block-container {{ max-width:930px; padding-top:2.2rem; padding-bottom:5rem; }}
    h1,h2,h3,p,label {{ color:var(--ledger-text); }}
    h1 {{ letter-spacing:-.045em; font-weight:600; }}
    [data-testid="stChatMessage"] {{ background:var(--ledger-surface); border:1px solid var(--ledger-border); border-radius:12px; padding:1rem 1.15rem; }}
    [data-testid="stChatInput"] {{ background:var(--ledger-surface); border:1px solid var(--ledger-border); border-radius:12px; }}
    [data-testid="stChatInput"] textarea {{ color:var(--ledger-text); background:var(--ledger-surface); }}
    [data-baseweb="select"] > div {{ color:var(--ledger-text); background:var(--ledger-surface); border-color:var(--ledger-border); }}
    [data-baseweb="popover"] {{ background:var(--ledger-surface); }}
    input, textarea {{ color:var(--ledger-text); background:var(--ledger-surface); border-color:var(--ledger-border); }}
    [data-testid="stDataFrame"] {{ border:1px solid var(--ledger-border); border-radius:8px; overflow:hidden; }}
    [data-testid="stExpander"] {{ border:1px solid var(--ledger-border); border-radius:8px; background:var(--ledger-surface); }}
    .stButton > button {{ border-radius:7px; border-color:var(--ledger-border); color:var(--ledger-text); background:var(--ledger-surface); min-height:2.4rem; }}
    .stButton > button:hover {{ border-color:var(--ledger-accent); color:var(--ledger-accent); }}
    .stButton > button:focus-visible, textarea:focus-visible, input:focus-visible {{ outline:3px solid var(--ledger-accent); outline-offset:2px; }}
    .ledger-brand {{ font-size:1.05rem; font-weight:700; letter-spacing:-.025em; margin:0 0 .2rem; }}
    .ledger-kicker {{ font-size:.72rem; color:var(--ledger-muted); margin:0 0 1.5rem; }}
    .ledger-rule {{ height:1px; background:var(--ledger-border); margin:1.1rem 0; }}
    .ledger-empty {{ padding:3.6rem 0 2rem; max-width:620px; }}
    .ledger-empty p {{ color:var(--ledger-muted); font-size:1.05rem; line-height:1.65; }}
    .ledger-caption {{ color:var(--ledger-muted); font-size:.82rem; }}
    code, pre {{ font-family:'IBM Plex Mono',monospace !important; }}
    @media (max-width:640px) {{ .block-container {{ padding:1.2rem 1rem 5rem; }} .ledger-empty {{ padding:2rem 0 1rem; }} }}
    </style>
    """, unsafe_allow_html=True)


def api_get(path):
    return requests.get(f"{API_URL}{path}", timeout=TIMEOUT)


def api_post(path, payload):
    return requests.post(f"{API_URL}{path}", json=payload, timeout=TIMEOUT)


def error_detail(response):
    try:
        payload = response.json()
        if isinstance(payload, dict):
            return str(payload.get("detail", response.text))
    except Exception:
        pass
    return response.text or f"HTTP {response.status_code}"


def load_chat(chat_id):
    response = api_get(f"/chats/{chat_id}")
    response.raise_for_status()
    return response.json()


def _format_value(value):
    if value is None:
        return "—"
    try:
        if pd.isna(value):
            return "—"
    except (TypeError, ValueError):
        pass
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, (int, float)):
        number = float(value)
        if number.is_integer():
            return f"{int(number):,}"
        return f"{number:,.2f}"
    return str(value)


def _numeric_columns(frame):
    return [column for column in frame.columns if pd.api.types.is_numeric_dtype(frame[column]) and not pd.api.types.is_bool_dtype(frame[column])]


def _date_columns(frame):
    dates = []
    for column in frame.columns:
        series = frame[column].dropna()
        if series.empty or pd.api.types.is_numeric_dtype(series):
            continue
        text = series.astype(str).str.strip()
        if text.str.match(r"^\d{4}-\d{2}(-\d{2})?([T ]\d{2}:\d{2}(:\d{2})?)?").all():
            parsed = pd.to_datetime(series, errors="coerce")
            if parsed.notna().all():
                dates.append(column)
    return dates


def _auto_axes(frame, chart_type, chart):
    columns = list(frame.columns)
    numeric = _numeric_columns(frame)
    dates = _date_columns(frame)
    non_numeric = [column for column in columns if column not in numeric]
    matching = isinstance(chart, dict) and chart.get("type") == chart_type
    x = chart.get("x") if matching else None
    y = chart.get("y") if matching else None
    series = chart.get("series") if matching else None
    if y not in columns or y not in numeric:
        y = numeric[0] if numeric else None
    if chart_type == "kpi":
        return None, y, None
    if chart_type == "scatter":
        if x not in columns or x not in numeric or x == y:
            candidates = [column for column in numeric if column != y]
            x = candidates[0] if candidates else None
    elif x not in columns:
        if chart_type == "line" and dates:
            x = dates[0]
        elif non_numeric:
            x = non_numeric[0]
        elif dates:
            x = dates[0]
        else:
            x = next((column for column in columns if column != y), columns[0] if columns else None)
    if x == y and chart_type != "kpi":
        alternatives = [column for column in columns if column != y]
        if chart_type == "line" and dates and dates[0] != y:
            x = dates[0]
        else:
            x = alternatives[0] if alternatives else None
    if series not in columns or series in (x, y):
        series = None
    return x, y, series


def _tooltip_columns(x, y, series):
    tips = []
    for column in (x, y, series):
        if column:
            tips.append(alt.Tooltip(field=column, type="quantitative" if column == y else "nominal"))
    return tips


def render_visualization(task, chart_type, chart, chart_limit):
    rows = task.get("rows") or []
    columns = task.get("columns") or (list(rows[0]) if rows else [])
    frame = pd.DataFrame(rows)
    if columns:
        frame = frame.reindex(columns=columns)
    if chart_type == "table":
        st.dataframe(frame, use_container_width=True, hide_index=True)
        return
    if frame.empty:
        st.caption("The query completed with no matching rows.")
        return
    x, y, series = _auto_axes(frame, chart_type, chart)
    if not y or (chart_type != "kpi" and not x):
        st.info("This view needs at least one numeric column and a category or date column. Showing the table instead.")
        st.dataframe(frame, use_container_width=True, hide_index=True)
        return
    title = chart.get("title") if isinstance(chart, dict) and chart.get("type") == chart_type and chart.get("title") else (y if chart_type == "kpi" else f"{y} by {x}")
    if chart_type == "kpi":
        value = frame[y].iloc[0] if y in frame.columns else None
        if len(frame) > 1:
            st.caption(f"The query returned {len(frame):,} rows; the KPI card shows the first value.")
        st.metric(label=title, value=_format_value(value))
        return
    if len(frame) > chart_limit:
        st.caption(f"Chart shows the first {chart_limit:,} of {len(frame):,} rows. Switch to Table for all fetched rows.")
        source = frame.head(chart_limit).copy()
    else:
        source = frame.copy()
    before = len(source)
    source[y] = pd.to_numeric(source[y], errors="coerce")
    source = source[source[y].notna()]
    if chart_type == "scatter":
        source[x] = pd.to_numeric(source[x], errors="coerce")
    source = source[source[x].notna()]
    if chart_type == "line" and x in _date_columns(source):
        source[x] = pd.to_datetime(source[x], errors="coerce")
        source = source[source[x].notna()]
    if chart_type == "pie":
        negatives = int((source[y] < 0).sum())
        if negatives:
            source = source[source[y] >= 0]
            st.caption(f"{negatives:,} row(s) with negative values are omitted from the pie chart.")
        categories = source[x].nunique()
        if categories > 6:
            st.caption("A pie chart is only recommended for up to 6 categories; consider a bar chart.")
    dropped = before - len(source)
    if dropped > 0:
        st.caption(f"{dropped:,} row(s) with empty or non-numeric values are omitted from the chart.")
    if source.empty:
        st.info("No plottable rows remain for this view. Showing the table instead.")
        st.dataframe(frame, use_container_width=True, hide_index=True)
        return
    tooltip = _tooltip_columns(x, y, series)
    base = alt.Chart(source)
    if chart_type == "line":
        x_type = "temporal" if pd.api.types.is_datetime64_any_dtype(source[x]) else "nominal"
        encoded = base.mark_line(point=True).encode(x=alt.X(field=x, type=x_type, title=x), y=alt.Y(field=y, type="quantitative", title=y), tooltip=tooltip)
    elif chart_type == "bar":
        encoded = base.mark_bar().encode(x=alt.X(field=x, type="nominal", title=x, sort=None), y=alt.Y(field=y, type="quantitative", title=y), tooltip=tooltip)
    elif chart_type == "horizontal_bar":
        encoded = base.mark_bar().encode(y=alt.Y(field=x, type="nominal", title=x, sort=None), x=alt.X(field=y, type="quantitative", title=y), tooltip=tooltip)
    elif chart_type == "pie":
        encoded = base.mark_arc(innerRadius=45).encode(theta=alt.Theta(field=y, type="quantitative"), color=alt.Color(field=x, type="nominal", title=x), tooltip=tooltip)
    else:
        encoded = base.mark_point(size=70, filled=True).encode(x=alt.X(field=x, type="quantitative", title=x), y=alt.Y(field=y, type="quantitative", title=y), tooltip=tooltip)
    if series and chart_type != "pie":
        encoded = encoded.encode(color=alt.Color(field=series, type="nominal", title=series))
    st.altair_chart(encoded.properties(title=alt.TitleParams(text=title, anchor="start"), height=360), use_container_width=True)


def render_result(result, message_id="0"):
    plan = result.get("plan") or {}
    if plan.get("breakdown"):
        st.caption(" · ".join(plan["breakdown"]))
    tasks = result.get("results", [])
    if not tasks:
        return
    chart_limit = int(st.session_state.get("query_settings", {}).get("chart_row_limit", 200))
    for index, task in enumerate(tasks):
        task_id = task.get("task_id", f"task_{index + 1}")
        if task.get("status") != "completed":
            st.warning(f"{task_id}: {task.get('error') or 'This part could not be completed.'}")
        elif not task.get("rows"):
            st.caption(f"{task_id}: The query completed with no matching rows.")
        else:
            chart = task.get("chart") if isinstance(task.get("chart"), dict) else {"type": "table"}
            spec_type = chart.get("type")
            default_view = spec_type if spec_type in VIEW_LABELS else "table"
            key = f"view-{message_id}-{task_id}-{index}"
            options = list(VIEW_LABELS)
            default_index = options.index(default_view)
            if len(tasks) > 1:
                st.caption(task_id)
            selected = st.selectbox("View", options, index=default_index, format_func=lambda value: VIEW_LABELS[value], key=key, label_visibility="collapsed")
            render_visualization(task, selected, chart, chart_limit)
        with st.expander(f"Query details · {task_id}"):
            st.write(f"**Status:** {task.get('status', 'unknown')}")
            if task.get("execution_ms") is not None:
                st.caption(f"Execution time: {task['execution_ms']} ms")
            st.code(task.get("sql") or "No query was produced.", language="sql")
            if task.get("corrections"):
                st.caption(f"Corrections: {task['corrections']}")
            if task.get("error"):
                st.error(task["error"])


def handle_plan_action(message_id, action, feedback):
    chat_id = st.session_state.chat_id
    try:
        with st.spinner("Running the approved analysis…" if action == "approve" else "Updating the plan…"):
            response = api_post(f"/chats/{chat_id}/plan", {"action": action, "feedback": feedback})
        if response.status_code >= 400:
            raise RuntimeError(error_detail(response))
        loaded = load_chat(chat_id)
        st.session_state.messages = loaded["messages"]
        st.session_state.pending_plan = loaded.get("pending_plan")
    except Exception as error:
        st.error(f"Could not update the plan: {error}")
        return
    st.rerun()


def render_plan_actions(message):
    result = message.get("result") or {}
    history = result.get("feedback_history") or []
    if history:
        st.caption("Feedback so far: " + " · ".join(f"“{item}”" for item in history))
    if st.button("Approve plan", key=f"approve-{message['id']}", type="primary", use_container_width=True):
        handle_plan_action(message["id"], "approve", "")
    feedback_key = f"feedback-{message['id']}"
    feedback = st.text_area("Request changes to the plan", key=feedback_key, placeholder="Explain what to change, add or remove…", height=80)
    cols = st.columns(2)
    if cols[0].button("Send feedback", key=f"send-feedback-{message['id']}", use_container_width=True):
        if not feedback or not feedback.strip():
            st.warning("Enter feedback before sending.")
        else:
            handle_plan_action(message["id"], "feedback", feedback.strip())
    if cols[1].button("Cancel plan", key=f"cancel-{message['id']}", use_container_width=True):
        handle_plan_action(message["id"], "cancel", "")


def show_error(error):
    st.error(f"Could not reach the analytics service: {error}. Check that the backend is running and try again.")


if "chat_id" not in st.session_state:
    st.session_state.chat_id = None
if "messages" not in st.session_state:
    st.session_state.messages = []
if "pending_plan" not in st.session_state:
    st.session_state.pending_plan = None
if "theme" not in st.session_state:
    st.session_state.theme = "Light"
if "query_settings" not in st.session_state:
    st.session_state.query_settings = {}

apply_theme(st.session_state.theme)

with st.sidebar:
    st.markdown('<p class="ledger-brand">Dispensary Ledger</p><p class="ledger-kicker">PHARMACY NETWORK · ANALYTICS</p>', unsafe_allow_html=True)
    if st.button("＋  New chat", use_container_width=True, type="primary"):
        try:
            response = api_post("/chats", {"title": "New analysis"})
            response.raise_for_status()
            st.session_state.chat_id = response.json()["id"]
            st.session_state.messages = []
            st.session_state.pending_plan = None
            st.rerun()
        except Exception as error:
            show_error(error)
    st.markdown('<div class="ledger-rule"></div>', unsafe_allow_html=True)
    st.subheader("Recent chats")
    try:
        chats = api_get("/chats").json().get("chats", [])
        if not chats:
            st.caption("Your saved analyses will appear here.")
        for chat in chats:
            if st.button(chat["title"], key=f"chat-{chat['id']}", use_container_width=True):
                loaded = load_chat(chat["id"])
                st.session_state.chat_id = chat["id"]
                st.session_state.messages = loaded["messages"]
                st.session_state.pending_plan = loaded.get("pending_plan")
                st.rerun()
    except Exception as error:
        st.caption(f"Chat history unavailable: {error}")
    st.markdown('<div class="ledger-rule"></div>', unsafe_allow_html=True)
    st.selectbox("Appearance", ["Light", "Dark"], key="theme", on_change=st.rerun)
    st.subheader("Query settings")
    st.caption(f"Backend · {API_URL}")
    try:
        query_settings = api_get("/config").json()
        st.session_state.query_settings = query_settings
        st.caption(f"Read-only · {query_settings['query_timeout_seconds']}s timeout · {query_settings['query_row_limit']:,} row limit · {query_settings['max_retries']} corrections")
    except Exception:
        st.caption("Query limits unavailable")
    model_options = []
    try:
        model_options = api_get("/models").json().get("models", [])
    except Exception:
        pass
    selected_model = st.selectbox("Tool-capable Groq model", [m["id"] for m in model_options], index=0 if model_options else None, key="selected_model", disabled=not model_options, help="Models are checked against Groq's live API for tool-calling support.")
    if not model_options:
        st.caption("No tool-capable models found. Check GROQ_API_KEY in the backend environment.")

if st.session_state.chat_id is None:
    try:
        response = api_post("/chats", {"title": "New analysis"})
        response.raise_for_status()
        st.session_state.chat_id = response.json()["id"]
    except Exception as error:
        show_error(error)

st.title("Pharmacy analysis")
if not st.session_state.messages:
    st.markdown('<div class="ledger-empty"><h2>What would you like to know?</h2><p>Ask about sales, stock, prescriptions, insurance coverage, or returns across your pharmacy network. You will review and approve a plain-language plan before any query runs.</p></div>', unsafe_allow_html=True)
    suggestions = ["Which medicines sold most last winter?", "Show stock expiring in the next 90 days", "Compare monthly sales by branch in 2025"]
    cols = st.columns(len(suggestions))
    for col, suggestion in zip(cols, suggestions):
        with col:
            if st.button(suggestion, key=f"suggest-{suggestion}", use_container_width=True):
                st.session_state.suggested = suggestion
                st.rerun()

for index, message in enumerate(st.session_state.messages):
    with st.chat_message("user" if message["role"] == "user" else "assistant"):
        st.markdown(message["content"])
        result = message.get("result")
        if result:
            if result.get("status") == "awaiting_approval":
                render_plan_actions(message)
            elif result.get("status") == "cancelled":
                st.caption("No queries were run.")
            elif result.get("results") is not None:
                render_result(result, message_id=str(message.get("id", index)))

has_pending = bool(st.session_state.get("pending_plan")) or any((message.get("result") or {}).get("status") == "awaiting_approval" for message in st.session_state.messages)
prompt = st.chat_input("Ask a question about pharmacy operations…", disabled=not st.session_state.chat_id or not model_options or has_pending)
if not prompt and st.session_state.get("suggested"):
    prompt = st.session_state.pop("suggested")
if prompt:
    with st.status("Preparing the analysis plan…", expanded=False) as status:
        succeeded = False
        try:
            response = api_post(f"/chats/{st.session_state.chat_id}/messages", {"content": prompt, "model": selected_model})
            if response.status_code >= 400:
                raise RuntimeError(error_detail(response))
            loaded = load_chat(st.session_state.chat_id)
            st.session_state.messages = loaded["messages"]
            st.session_state.pending_plan = loaded.get("pending_plan")
            succeeded = True
            status.update(label="Plan ready for review" if st.session_state.pending_plan else "Analysis complete", state="complete")
        except Exception as error:
            status.update(label="Request failed", state="error")
            st.error(f"Could not reach the analytics service: {error}. Check that the backend is running and try again.")
        if succeeded:
            st.rerun()
