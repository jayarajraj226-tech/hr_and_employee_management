import streamlit as st

from models.notification import Notification
from utils.authentication import require_role


user = require_role(["Admin", "HR", "Manager", "Team Leader", "Employee"])

st.title("Notifications", icon=":material/notifications:", anchor=False)
st.caption("Real-time workspace alerts for tasks, leave approvals, attendance, and performance reviews.")

unread_cnt = Notification.get_unread_count(user["user_id"])

with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
    with st.container(horizontal=True, width="content", gap="small", vertical_alignment="center"):
        st.badge(f"{unread_cnt} unread", color="orange" if unread_cnt else "green")
        show_unread_only = st.toggle("Show unread only", value=False)
    if unread_cnt > 0:
        if st.button("Mark all as read", icon=":material/done_all:", type="primary"):
            Notification.mark_all_read(user["user_id"])
            st.rerun()

items = Notification.get_for_user(user["user_id"], unread_only=show_unread_only)

if not items:
    st.info("You're all caught up — no notifications to display.", icon=":material/notifications_off:")
else:
    type_colors = {
        "task": "violet",
        "leave": "blue",
        "warning": "orange",
        "performance": "green",
        "info": "gray",
    }
    for nid, title, message, ntype, rec_id, is_read, created_at in items:
        with st.container(border=True):
            with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
                with st.container(horizontal=True, width="content", gap="small", vertical_alignment="center"):
                    st.markdown(f"**{title}**" if not is_read else title)
                    st.badge(ntype.title(), color=type_colors.get(ntype, "blue"))
                    if not is_read:
                        st.badge("New", color="orange")
                if not is_read:
                    if st.button("Mark read", key=f"read_{nid}", icon=":material/check:"):
                        Notification.mark_read(nid, user["user_id"])
                        st.rerun()
            st.write(message)
            st.caption(created_at)
