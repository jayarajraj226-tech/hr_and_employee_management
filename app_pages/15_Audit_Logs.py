import pandas as pd
import streamlit as st

from models.audit import AuditLog
from utils.authentication import require_role


user = require_role(["Admin"])

st.title("Audit logs", icon=":material/policy:", anchor=False)
st.caption("Security and operational audit trail across authentication, tasks, attendance, leave, and settings.")

c1, c2 = st.columns(2)
with c1:
    entity_filter = st.selectbox(
        "Entity type",
        ["All", "task", "leave", "attendance", "performance_review", "user", "team", "system_settings"],
    )
with c2:
    limit = st.selectbox("Show recent entries", [50, 100, 250, 500], index=1)

logs = AuditLog.get_logs(limit=limit, entity_filter=entity_filter)
if logs:
    df = pd.DataFrame(
        [
            {
                "Audit ID": r[0],
                "User": r[1],
                "Role": r[2],
                "Action": r[3],
                "Entity": r[4],
                "Entity ID": r[5] or "-",
                "Details": r[6] or "-",
                "Timestamp": r[7],
            }
            for r in logs
        ]
    )
    st.dataframe(df, width="stretch", hide_index=True)
    st.download_button(
        "Export audit logs CSV",
        data=df.to_csv(index=False).encode("utf-8"),
        file_name="audit_logs.csv",
        mime="text/csv",
        icon=":material/download:",
    )
else:
    st.info("No audit log entries recorded yet.", icon=":material/info:")
