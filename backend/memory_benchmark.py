
import time
import psutil
from datetime import datetime

def find_backend():
    for process in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            cmd = " ".join(process.info["cmdline"] or []).lower()
            if "uvicorn" in cmd and "app.main" in cmd:
                return psutil.Process(process.info["pid"])
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return None


def get_process_tree(root):
    processes = [root] + root.children(recursive=True)
    total_rss = 0
    total_uss = 0

    for process in processes:
        try:
            total_rss += process.memory_info().rss
            try:
                total_uss += process.memory_full_info().uss
            except (psutil.AccessDenied, AttributeError):
                pass
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    return total_rss / (1024 ** 2), total_uss / (1024 ** 2)


print("PLA-AI Backend Memory Monitor")
print("Waiting for Uvicorn...")

while True:
    backend = find_backend()

    if backend is None:
        print("Backend process not found. Start Uvicorn first.")
        time.sleep(3)
        continue

    print(f"Monitoring PID: {backend.pid}")
    peak_rss = 0
    peak_uss = 0

    try:
        while backend.is_running():
            rss, uss = get_process_tree(backend)

            peak_rss = max(peak_rss, rss)
            peak_uss = max(peak_uss, uss)

            timestamp = datetime.now().strftime("%H:%M:%S")

            print(
                f"[{timestamp}] "
                f"RSS: {rss:8.1f} MB | "
                f"USS: {uss:8.1f} MB | "
                f"Peak RSS: {peak_rss:8.1f} MB"
            )

            time.sleep(2)

    except (psutil.NoSuchProcess, psutil.AccessDenied):
        pass

    print("\nBackend process stopped.")
    print(f"Peak RSS: {peak_rss:.1f} MB")
    print(f"Peak USS: {peak_uss:.1f} MB")
    break

