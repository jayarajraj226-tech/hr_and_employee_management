from html import escape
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


def trigger_heroic_fx(message, effect="pulse", icon=":material/verified:"):
    """Queue a professional animated confirmation + toast to fire cleanly after st.rerun()."""
    st.session_state["heroic_fx"] = {
        "message": message,
        "effect": effect,
        "icon": icon,
    }


def render_heroic_fx():
    """Render a sleek enterprise animated confirmation banner and toast."""
    fx = st.session_state.pop("heroic_fx", None)
    if not fx:
        return

    msg = str(fx.get("message", "Action completed!"))
    icon = fx.get("icon", ":material/verified:")
    effect = fx.get("effect", "pulse")
    is_neutral = effect == "toast"

    accent = "#38BDF8" if is_neutral else "#34D399"
    glow = "rgba(56, 189, 248, 0.22)" if is_neutral else "rgba(52, 211, 153, 0.25)"

    st.toast(msg, icon=icon)
    st.html(
        f"""
        <style>
        @keyframes wfSlideIn {{
            0% {{ opacity: 0; transform: translateY(-10px) scale(0.985); }}
            100% {{ opacity: 1; transform: translateY(0) scale(1); }}
        }}
        @keyframes wfCheckDraw {{
            0% {{ stroke-dashoffset: 36; }}
            100% {{ stroke-dashoffset: 0; }}
        }}
        @keyframes wfRingPulse {{
            0% {{ box-shadow: 0 0 0 0 {glow}; }}
            70% {{ box-shadow: 0 0 0 10px rgba(52, 211, 153, 0); }}
            100% {{ box-shadow: 0 0 0 0 rgba(52, 211, 153, 0); }}
        }}
        .wf-pro-banner {{
            display: flex;
            align-items: center;
            gap: 12px;
            padding: 12px 16px;
            border-radius: 12px;
            background: linear-gradient(135deg, #141B26 0%, #192334 100%);
            border: 1px solid {accent}55;
            box-shadow: 0 10px 28px rgba(0, 0, 0, 0.35), 0 0 18px {glow};
            animation: wfSlideIn 0.35s cubic-bezier(0.22, 1, 0.36, 1) forwards;
            margin-bottom: 10px;
        }}
        .wf-pro-icon {{
            width: 30px;
            height: 30px;
            border-radius: 999px;
            background: {accent}20;
            border: 1.5px solid {accent};
            display: flex;
            align-items: center;
            justify-content: center;
            flex-shrink: 0;
            animation: wfRingPulse 1.4s ease-out 1;
        }}
        .wf-pro-check {{
            stroke: {accent};
            stroke-width: 2.5;
            stroke-linecap: round;
            stroke-linejoin: round;
            fill: none;
            stroke-dasharray: 36;
            stroke-dashoffset: 36;
            animation: wfCheckDraw 0.45s 0.12s cubic-bezier(0.22, 1, 0.36, 1) forwards;
        }}
        .wf-pro-text {{
            color: #F1F5F9;
            font-size: 14px;
            font-weight: 600;
            letter-spacing: 0.01em;
        }}
        </style>
        <div class="wf-pro-banner">
            <div class="wf-pro-icon">
                <svg width="16" height="16" viewBox="0 0 24 24">
                    <path class="wf-pro-check" d="M5 13l4 4L19 7" />
                </svg>
            </div>
            <div class="wf-pro-text">{escape(msg)}</div>
        </div>
        """
    )
