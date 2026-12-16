from pathlib import Path
import streamlit as st


def load_css():
    css_path = Path(__file__).resolve().parent.parent / "assets" / "style.css"
    if css_path.exists():
        css = css_path.read_text(encoding="utf-8")
        st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def inject_heroic_button_css():
    """Add smooth hover lift, glow, and heroic click-press animations to buttons."""
    st.html(
        """
        <style>
        div.stButton > button,
        div.stFormSubmitButton > button,
        div.stDownloadButton > button,
        div.stLinkButton > a {
            transition: transform 0.18s cubic-bezier(0.22, 1, 0.36, 1),
                        box-shadow 0.22s ease,
                        filter 0.18s ease !important;
        }
        div.stButton > button:hover,
        div.stFormSubmitButton > button:hover,
        div.stDownloadButton > button:hover,
        div.stLinkButton > a:hover {
            transform: translateY(-2px) scale(1.015);
            box-shadow: 0 8px 22px rgba(79, 70, 229, 0.38);
            filter: brightness(1.06);
        }
        div.stButton > button:active,
        div.stFormSubmitButton > button:active,
        div.stDownloadButton > button:active,
        div.stLinkButton > a:active {
            transform: translateY(1px) scale(0.97);
            box-shadow: 0 2px 8px rgba(79, 70, 229, 0.25);
        }
        </style>
        """
    )


def trigger_heroic_fx(message, effect="balloons", icon=":material/celebration:"):
    """Queue a celebratory animation + toast to fire cleanly after st.rerun()."""
    st.session_state["heroic_fx"] = {
        "message": message,
        "effect": effect,
        "icon": icon,
    }


def render_heroic_fx():
    """Play any queued heroic animation and toast notification."""
    fx = st.session_state.pop("heroic_fx", None)
    if not fx:
        return

    effect = fx.get("effect", "balloons")
    msg = fx.get("message", "Action completed!")
    icon = fx.get("icon", ":material/celebration:")

    if effect == "balloons":
        st.balloons()
    elif effect == "snow":
        st.snow()

    st.toast(msg, icon=icon)
    st.success(msg, icon=icon)
