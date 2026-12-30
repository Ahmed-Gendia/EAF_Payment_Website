"""Start both synthetic portals from the project directory."""
import subprocess,sys,time
processes=[]
try:
    for port in (8000,8001):
        processes.append(subprocess.Popen([sys.executable,'manage.py','runserver',f'127.0.0.1:{port}','--noreload','--nostatic']))
    print('Applicant http://localhost:8000/   Staff http://127.0.0.1:8001/',flush=True)
    while all(p.poll() is None for p in processes):
        time.sleep(1)
except KeyboardInterrupt:
    pass
finally:
    for p in processes:
        if p.poll() is None:
            p.terminate()
        p.wait()

