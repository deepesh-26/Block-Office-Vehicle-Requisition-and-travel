"""
Task 5 demonstration: two requisitions for the same vehicle and date are
approved at the same moment. Exactly one must succeed; the other must be
refused with a clear response.

Requisitions #1 and #2 in the seed data are both for a Jeep on the same
date. This script fires both approvals against the SAME vehicle (id=1)
at the same instant using two threads, and prints the raw HTTP responses.

Run against a freshly-seeded, already-running server:
    cd backend && python seed.py && python app.py &
    cd demo && python concurrency_demo.py
"""
import threading
import time
import requests

BASE_URL = "http://127.0.0.1:5000"
VEHICLE_ID = 1  # TN-01-A-1234, a Jeep
REQUISITION_IDS = (1, 2)  # both raised for the same date, same vehicle type

results = {}
barrier = threading.Barrier(2)


def approve(req_id):
    barrier.wait()  # line both threads up so the requests fire together
    resp = requests.post(
        f"{BASE_URL}/api/requisitions/{req_id}/approve",
        json={"vehicle_id": VEHICLE_ID},
        timeout=10,
    )
    results[req_id] = (resp.status_code, resp.json())


def main():
    threads = [threading.Thread(target=approve, args=(rid,)) for rid in REQUISITION_IDS]
    start = time.time()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    elapsed = time.time() - start

    print(f"Fired {len(REQUISITION_IDS)} concurrent approval requests for vehicle "
          f"id={VEHICLE_ID} in {elapsed:.3f}s\n")

    succeeded = [rid for rid, (code, _) in results.items() if code == 200]
    failed = [rid for rid, (code, _) in results.items() if code != 200]

    for rid in REQUISITION_IDS:
        code, body = results[rid]
        print(f"--- Requisition #{rid}: HTTP {code} ---")
        print(body)
        print()

    print("=" * 60)
    if len(succeeded) == 1 and len(failed) == 1:
        print(f"PASS: exactly one requisition succeeded (#{succeeded[0]}), "
              f"the other was refused (#{failed[0]}).")
    else:
        print(f"FAIL: expected exactly 1 success and 1 failure, got "
              f"succeeded={succeeded}, failed={failed}")
    print("=" * 60)


if __name__ == "__main__":
    main()
