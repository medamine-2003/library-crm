#!/usr/bin/env bash
set -euo pipefail

export KUBECONFIG="${KUBECONFIG:-$HOME/.kube/config}"
NAMESPACE="library-crm"
PF_PIDS=()

cleanup() {
  for pid in "${PF_PIDS[@]:-}"; do
    if kill -0 "$pid" 2>/dev/null; then
      kill "$pid" 2>/dev/null || true
    fi
  done
}
trap cleanup EXIT

echo "=== 1. Checking Traefik Ingress on http://localhost ==="
if curl -sS -o /dev/null --max-time 3 http://localhost/members; then
  echo "Using Traefik Ingress at http://localhost"
  MEMBERS_URL="http://localhost/members"
  LOANS_URL="http://localhost/loans"
else
  echo "Traefik Ingress not reachable on localhost:80; falling back to kubectl port-forward..."
  kubectl -n "$NAMESPACE" port-forward svc/member-service 18001:8000 >/dev/null 2>&1 &
  PF_PIDS+=($!)
  kubectl -n "$NAMESPACE" port-forward svc/loan-service 18002:8000 >/dev/null 2>&1 &
  PF_PIDS+=($!)
  sleep 2
  MEMBERS_URL="http://localhost:18001/members"
  LOANS_URL="http://localhost:18002/loans"
fi

echo "=== 2. Creating test member (POST ${MEMBERS_URL}) ==="
MEMBER_RESP=$(curl -sSf -X POST "$MEMBERS_URL" \
  -H "Content-Type: application/json" \
  -d '{"name":"Ada Lovelace","email":"ada@library.org","membership_tier":"gold"}')
echo "$MEMBER_RESP"
MEMBER_ID=$(python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])' <<< "$MEMBER_RESP")
echo "Created MEMBER_ID=${MEMBER_ID}"

echo "=== 3. Creating test loan (POST ${LOANS_URL}) ==="
LOAN_RESP=$(curl -sSf -X POST "$LOANS_URL" \
  -H "Content-Type: application/json" \
  -d "{\"member_id\":\"${MEMBER_ID}\",\"book_isbn\":\"978-0132350884\",\"book_title\":\"Clean Code\"}")
echo "$LOAN_RESP"
LOAN_ID=$(python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])' <<< "$LOAN_RESP")
echo "Created LOAN_ID=${LOAN_ID}"

echo "=== 4. Flagging loan overdue (POST ${LOANS_URL}/${LOAN_ID}/flag-overdue) ==="
OVERDUE_RESP=$(curl -sSf -X POST "${LOANS_URL}/${LOAN_ID}/flag-overdue")
echo "$OVERDUE_RESP"

echo "=== 5. Waiting 3s for Dapr Pub/Sub delivery to notification-service ==="
sleep 3

echo "=== 6. Checking notification-service logs ==="
LOGS=$(kubectl logs -l app=notification-service -n "$NAMESPACE" -c notification-service --tail=20)
echo "$LOGS"

if grep -q "$LOAN_ID" <<< "$LOGS"; then
  echo "SUCCESS: Overdue alert for loan ${LOAN_ID} received by notification-service!"
else
  echo "ERROR: Expected loan ${LOAN_ID} in notification-service logs." >&2
  exit 1
fi
