// Test de charge k6 — JobBoot (endpoints lecture authentifiés)
// Usage :
//   k6 run -e BASE_URL=http://localhost:8000 -e TOKEN=<jwt> loadtest/k6_jobs.js
// Pré-requis staging : relever RATE_LIMIT_REQUESTS_PER_MINUTE sur l'instance testée.
import http from "k6/http";
import { check, sleep } from "k6";

export const options = {
  stages: [
    { duration: "30s", target: 10 },
    { duration: "1m", target: 50 },
    { duration: "30s", target: 0 },
  ],
  thresholds: {
    http_req_failed: ["rate<0.01"],
    http_req_duration: ["p(95)<500"],
  },
};

const BASE_URL = __ENV.BASE_URL || "http://localhost:8000";
const TOKEN = __ENV.TOKEN || "";

export default function () {
  const headers = {
    Authorization: `Bearer ${TOKEN}`,
    "Content-Type": "application/json",
  };

  const jobs = http.get(`${BASE_URL}/api/jobs?limit=100&offset=0`, { headers });
  check(jobs, {
    "jobs status 200": (r) => r.status === 200,
    "jobs has total": (r) => r.json().total !== undefined,
  });

  const me = http.get(`${BASE_URL}/api/auth/me`, { headers });
  check(me, { "me status 200": (r) => r.status === 200 });

  sleep(0.1);
}
