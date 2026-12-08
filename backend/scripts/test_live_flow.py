import json
import sys
import time
import urllib.request

def main():
    base_url = "http://localhost:5173/api/v1"

    # 0. Authenticate as seeded customer
    print("[0] Signing in as arjun@example.com...")
    login_req = urllib.request.Request(
        f"{base_url}/auth/login",
        data=json.dumps({"email": "arjun@example.com", "password": "SeatLock@123"}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(login_req) as resp:
        auth_res = json.loads(resp.read().decode())
        token = auth_res["accessToken"]
        print(f"    Authenticated as {auth_res['user']['fullName']} ({auth_res['user']['role']})")

    auth_headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}",
    }

    # 1. Trips search
    print("[1] Querying trips...")
    req = urllib.request.Request(f"{base_url}/trips?origin=NDLS&destination=MMCT&date=2026-11-10&travelClass=2A")
    with urllib.request.urlopen(req) as resp:
        trips = json.loads(resp.read().decode())
        print(f"    Found {len(trips)} trip(s): {trips[0]['name']} (Trip #{trips[0]['tripNumber']})")
        trip_id = trips[0]["id"]

    # 2. Coaches for trip
    print("[2] Fetching coaches...")
    req = urllib.request.Request(f"{base_url}/trips/{trip_id}/coaches")
    with urllib.request.urlopen(req) as resp:
        coaches = json.loads(resp.read().decode())
        print(f"    Found {len(coaches)} coach(es): {[c['code'] for c in coaches]}")
        # pick coach B1
        coach_b1 = next(c for c in coaches if c["code"] == "B1")

    # 3. Seats in coach B1
    print("[3] Fetching seats for coach B1...")
    req = urllib.request.Request(f"{base_url}/trips/{trip_id}/seats?coachId={coach_b1['id']}")
    with urllib.request.urlopen(req) as resp:
        seats = json.loads(resp.read().decode())
        avail = [s for s in seats if s["inventoryStatus"] == "AVAILABLE"]
        print(f"    Total seats: {len(seats)}, Available: {len(avail)}")
        selected_seat = avail[0]
        print(f"    Selected Seat: {selected_seat['seatNumber']} ({selected_seat['position']}) ID: {selected_seat['id']}")

    # 4. Create Hold
    print("[4] Creating hold on seat...")
    hold_payload = {
        "tripId": trip_id,
        "seatId": selected_seat["id"],
        "seatNumber": selected_seat["seatNumber"],
        "coachCode": selected_seat["coachCode"],
        "passenger": {
            "fullName": "Arjun Mehta",
            "email": "arjun@example.com",
            "phoneNumber": "+91 98765 43210"
        }
    }
    hold_req = urllib.request.Request(
        f"{base_url}/reservations",
        data=json.dumps(hold_payload).encode(),
        headers={**auth_headers, "Idempotency-Key": f"flow-test-{int(time.time() * 1000)}"},
        method="POST"
    )
    with urllib.request.urlopen(hold_req) as resp:
        hold_res = json.loads(resp.read().decode())
        print(f"    Hold created successfully! Status: {hold_res['status']}, Ref: {hold_res['reservationId']}, Total: INR {hold_res['totalFare']}")
        reservation_id = hold_res["reservationId"]

    # 5. Confirm Hold
    print("[5] Confirming reservation...")
    confirm_payload = {"paymentMethod": "UPI", "simulatedOutcome": "SUCCESS"}
    confirm_req = urllib.request.Request(
        f"{base_url}/reservations/{reservation_id}/confirm",
        data=json.dumps(confirm_payload).encode(),
        headers=auth_headers,
        method="POST"
    )
    with urllib.request.urlopen(confirm_req) as resp:
        confirmed = json.loads(resp.read().decode())
        print(f"    Confirmed successfully! Status: {confirmed['status']}, ConfirmedAt: {confirmed['confirmedAt']}")
        print(f"    Breakdown: {confirmed['fareBreakdown']}")

    # 6. Verify seat is now BOOKED
    print("[6] Verifying seat status in inventory...")
    req = urllib.request.Request(f"{base_url}/trips/{trip_id}/seats?coachId={coach_b1['id']}")
    with urllib.request.urlopen(req) as resp:
        seats = json.loads(resp.read().decode())
        seat_now = next(s for s in seats if s["id"] == selected_seat["id"])
        print(f"    Seat {seat_now['seatNumber']} inventoryStatus is now: {seat_now['inventoryStatus']}")
        assert seat_now["inventoryStatus"] == "BOOKED"

    print("\nALL VERIFICATIONS PASSED CLEANLY!")

if __name__ == "__main__":
    main()
