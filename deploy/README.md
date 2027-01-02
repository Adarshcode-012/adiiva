# Single-host deployment

[Public reader](https://adiiva.13.201.4.79.sslip.io) · [Service health](https://adiiva.13.201.4.79.sslip.io/health)

The initial build raced to publish the API and migration images under one tag. Separate image tags fixed the conflict. Compose started the database, migration, API, worker and Caddy. The health endpoint returned ready over HTTPS from outside EC2. The certificate took two retries to become available.

The Mumbai instance runs Ubuntu on t3.small with Standard CPU credits. AWS Budgets accepted a Zero spend budget. Check the notification subscription separately. The web ports are public and SSH is restricted to a single IPv4. No database port is open on the security group.

This deployment uses the instance's automatically assigned public address. A stop and start can change it. If that happens, verify the new address and host key, repeat the startup command and update the published URL. Do not start resources on a paid plan.

1. In AWS open Billing and Cost Management → Free Tier and Credits. Confirm the free plan, usable credit balance and expiry. Under Budgets → Create budget → Use a template → Zero spend budget, enter the notification email and create the budget. Check the subscription. An alert is not a spending cap.
2. [Mumbai pricing snapshot](../results/aws-prices.txt) and [scenario](../results/submission.json) give $21.83 before credits per 730 hours for one Linux t3.small, a 20 GiB gp3 disk and one public IPv4. $100 covers about 4.58 months only if fully available and valid. Transfers, snapshots and excess CPU usage are excluded. Select Standard CPU credits. Check for existing resources first.
3. In ap-south-1 open EC2 → Instances. Reuse the existing machine after checking its OS, data and current charges. If resizing is safe, stop the instance, choose Actions → Instance settings → Change instance type → t3.small and start it. Record its current public IPv4. Keep inbound web ports 80 and 443. Allow SSH temporarily only from your own public IPv4 /32. Keep PostgreSQL private. Verify the host fingerprint against EC2 system logs.
4. On Ubuntu with Docker Engine and the Compose plugin installed per [Docker's instructions](https://docs.docker.com/engine/install/ubuntu/), run the following in the SSH session. Enter the Groq Free credential at the hidden prompt only. The script prepares swap and private secrets, starts Compose and tries Caddy HTTPS. For Amazon Linux use the matching OS installation instructions and ec2-user login.

```sh
sudo docker compose version
git clone https://github.com/Adarshcode-012/adiiva.git
cd adiiva
read -rp 'Current public IPv4: ' ip
bash deploy/start.sh "$ip"
```

5. From Windows PowerShell, copy only the demo invitation into the clipboard over SSH, substituting the verified host and user. Deliver it privately to reviewers, clear the clipboard and remove SSH ingress. Never share the administrator credential or the environment file.

```powershell
$ip = Read-Host "EC2 public IPv4"
ssh -i "$HOME\Downloads\adiiva-key.pem" "ubuntu@$ip" "cd adiiva && sed -n 's/^DEMO_TOKEN=//p' .env" | Set-Clipboard
```

Use Reviewer on the HTTPS site to submit a topic and Reader to fetch results. A new catalogue starts empty. If TLS fails, HTTP is for anonymous reads only. Never send an invitation over HTTP. Reboot and verify the health endpoint, worker status and retained data. From a separate network run `python -m scripts.site_check https://PUBLIC-IP.sslip.io` with the actual address. The smoke probe cannot establish peak performance.

The edge blocks administrative operations. Generation requires an invitation and a signed reader. Limits apply per signed profile in one process. Profile creation has an additional network limit. Sessions can be replaced and process counters reset on reboot. Rotate a leaked invitation and use persistent per-invitation limits before wider access.

## Reboot check

After a graceful OS reboot, the Linux boot ID changed. All four services restarted automatically. An initial HTTP 502 cleared during startup. The ordered checksum of claim IDs and sentences was identical before and after. [Boot test](../results/reboot.txt) · [External reader](../results/post-reboot.txt)

## Live deployment snapshot

The current sample includes 16 candidates and 5 kept. The list-price floor is $1.652 per 1,000 kept. The budget target is $0.50. Only completed worker records enter this calculation. It excludes unpriced infrastructure and unreported retries.

The external smoke test made 14 sequential HTTPS fetches and delivered 12 distinct claims. Client p99 was 78.57 ms. This small probe includes internet latency and cannot establish peak server performance.

[Deployment decisions](../results/samples-current.jsonl) are exported from the live PostgreSQL reports. Each line contains the machine decision, source, checks, reasons and cost. [Recorded usage](../results/live-summary.json) counts successful model calls once per request hash in completed job ledgers, including rejected candidates. MiniLM runs locally. The original ten-topic sample is historical. A quota wait is not a completed topic.

Run `python -m scripts.site_check https://adiiva.13.201.4.79.sslip.io` from a separate computer. [Test output](../results/site-check.txt) includes both filter combinations. [Separate reader sessions](../results/live-reads.json) show plural and typo delivery and no repeats for the first reader. The expanded smoke test returned seven distinct claims for Cattle. Searching Cow afterward returned no repeats.
