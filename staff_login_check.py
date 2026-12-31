import os,sys,time,getpass
from pathlib import Path
root=Path(__file__).resolve().parent
home=(root/'../../work').resolve()
if not sys.stdin.isatty() or not sys.stdout.isatty() or os.getenv('EAF_STAGE')!='0':
    sys.exit('Interactive local development only')
os.environ['DJANGO_SETTINGS_MODULE']='settings'
import django
django.setup()
from django.conf import settings
from django.db import connection
from django.test import Client
from django.contrib.auth.hashers import check_password
from registry.models import User, Attempt, cipher
from django.utils import timezone
from datetime import timedelta
import pyotp
if settings.STAGE or connection.vendor!='sqlite' or Path(connection.settings_dict['NAME']).resolve()!=home/'registry.sqlite3':
    sys.exit('Unexpected database')
u=User.objects.get(username='testadmin',is_superuser=True,is_staff=True,is_active=True)
def finish(msg):
    print(msg)
    (home/'staff-login-result.txt').write_text(msg,encoding='utf8')
    sys.exit()
if Attempt.objects.filter(ip='127.0.0.1',created__gt=timezone.now()-timedelta(minutes=5)).count()>=20:
    finish('Wait five minutes before checking again.')
print('EAF local staff login check - testadmin - input is hidden. No credentials are recorded.')
pw=getpass.getpass('Current password: ')
if not pw: sys.exit()
ok=check_password(pw,u.password)
if not ok and not check_password(pw.strip(),u.password):
    finish('Password mismatch. Check keyboard layout or use local changepassword.')
if ok and pw!=pw.strip():
    finish('Password matches but login strips leading or trailing whitespace.')
print('Password accepted. Use a NEW 6-digit code from your EAF testadmin Authenticator entry.')
code=getpass.getpass('Authenticator code: ').strip()
if not code: sys.exit()
t=pyotp.TOTP(cipher().decrypt(u.otp).decode())
now=int(time.time())
if not t.verify(code,for_time=now):
    if any(t.verify(code,for_time=now+i*30) for i in (-2,-1,1,2)):
        finish('Code matches an adjacent time interval. Sync clocks and retry with a fresh code.')
    finish('Authenticator mismatch. Check EAF entry and device time before re-enrollment.')
if u.last_step>=now//30: finish('Code already used. Wait for the next code.')
c=Client(HTTP_HOST='127.0.0.1:8001',enforce_csrf_checks=True)
c.get('/')
r=c.post('/',dict(username=u.username,password=pw,otp=code,csrfmiddlewaretoken=c.cookies[settings.CSRF_COOKIE_NAME].value))
if r.status_code==302 and c.session.get('_auth_user_id')==str(u.pk):
    c.logout()
    finish('Successful Django staff login with password and MFA. Wait for the next code before logging in via browser.')
finish('Login refused after credential checks. Retry with a fresh code.')
