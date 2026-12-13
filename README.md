# WorkForce Pro

WorkForce Pro is a Streamlit employee and HR management system.

## Run locally

```powershell
python -m pip install -r requirements.txt
streamlit run app.py
```

## First login

Create an administrator through setup:

```powershell
python setup_admin.py
```

## Streamlit Community Cloud login

In the Streamlit Cloud app settings, add this under **Secrets**:

```toml
[admin]
username = "jayaraj"
password = "your-new-admin-password"
```

Save the secrets and reboot the app. The admin account is created automatically if it does not already exist.
