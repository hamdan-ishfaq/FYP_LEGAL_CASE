import re
from collections import defaultdict, Counter
from pathlib import Path

LOG_FILE = Path("regional_scrape_run.log")

if not LOG_FILE.exists():
    print("regional_scrape_run.log not found!")
    exit(1)

print("Reading and parsing entire regional_scrape_run.log ...", flush=True)
text = LOG_FILE.read_text(encoding="utf-8", errors="ignore")
lines = text.splitlines()
print(f"Total lines in log: {len(lines)}")

ip_pattern = re.compile(r'(\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}:\d+\b)')
success_pattern = re.compile(r'-> SUCCESS \((.*?)\):')
attempt_pattern = re.compile(r'\[attempt \d+\] (.*?)(?: -> (.*))?$')

ip_stats = defaultdict(lambda: {
    "success": 0,
    "fail": 0,
    "errors": Counter(),
    "country": set(),
    "chars_collected": 0,
    "streak_max": 0,
    "current_streak": 0
})

direct_success = 0
direct_429 = 0
direct_fail = 0

all_error_types = Counter()
successful_ports = Counter()
failed_ports = Counter()

# Parse line by line to track sequences and streaks
current_case_id = None

for line in lines:
    line_str = line.strip()
    
    # Check if case header
    if "site_id=" in line_str:
        m_case = re.search(r'site_id=(\d+)', line_str)
        if m_case:
            current_case_id = m_case.group(1)
            
    # Check success
    if "-> SUCCESS" in line_str:
        m_succ = success_pattern.search(line_str)
        if m_succ:
            source = m_succ.group(1).strip()
            # extract chars
            m_chars = re.search(r': (\d+) chars', line_str)
            chars = int(m_chars.group(1)) if m_chars else 0
            
            if "DIRECT" in source:
                direct_success += 1
            else:
                m_ip = ip_pattern.search(source)
                if m_ip:
                    ip = m_ip.group(1)
                    ip_stats[ip]["success"] += 1
                    ip_stats[ip]["chars_collected"] += chars
                    ip_stats[ip]["current_streak"] += 1
                    if ip_stats[ip]["current_streak"] > ip_stats[ip]["streak_max"]:
                        ip_stats[ip]["streak_max"] = ip_stats[ip]["current_streak"]
                    
                    port = ip.split(":")[-1]
                    successful_ports[port] += 1
                    
                    # Country label
                    m_ctry = re.search(r'\(([A-Z]{2}|MIXED|CUSTOM)', source)
                    if m_ctry:
                        ip_stats[ip]["country"].add(m_ctry.group(1))
                        
    # Check attempt / failure
    if "[attempt" in line_str or "[direct" in line_str:
        if "DIRECT" in line_str or "[direct" in line_str:
            if "429" in line_str:
                direct_429 += 1
            elif "->" in line_str:
                direct_fail += 1
        else:
            m_ip = ip_pattern.search(line_str)
            if m_ip:
                ip = m_ip.group(1)
                ip_stats[ip]["fail"] += 1
                ip_stats[ip]["current_streak"] = 0
                
                port = ip.split(":")[-1]
                failed_ports[port] += 1
                
                # Country label
                m_ctry = re.search(r'\(([A-Z]{2}|MIXED|CUSTOM)', line_str)
                if m_ctry:
                    ip_stats[ip]["country"].add(m_ctry.group(1))
                
                # Classify error
                err_text = line_str.split("->")[-1].strip() if "->" in line_str else "Unknown"
                if "timed out" in err_text or "TimeoutError" in err_text:
                    err_cat = "Timeout (Read/Connect)"
                elif "10061" in err_text or "actively refused" in err_text:
                    err_cat = "Connection Refused (10061)"
                elif "10054" in err_text or "forcibly closed" in err_text:
                    err_cat = "Connection Reset (10054)"
                elif "429" in err_text:
                    err_cat = "HTTP 429 Rate Limit"
                elif "403" in err_text or "Forbidden" in err_text or "Bulk" in err_text:
                    err_cat = "HTTP 403 / Bot Block"
                elif "400" in err_text:
                    err_cat = "HTTP 400 Bad Request"
                elif "404" in err_text:
                    err_cat = "HTTP 404 Tunnel"
                elif "405" in err_text:
                    err_cat = "HTTP 405 Method Not Allowed"
                elif "500" in err_text:
                    err_cat = "HTTP 500 Server Error"
                elif "502" in err_text or "503" in err_text:
                    err_cat = "HTTP 502/503 Bad Gateway"
                elif "CERTIFICATE" in err_text:
                    err_cat = "SSL Certificate Error"
                elif "IncompleteRead" in err_text:
                    err_cat = "Incomplete Read"
                else:
                    err_cat = err_text[:40]
                    
                ip_stats[ip]["errors"][err_cat] += 1
                all_error_types[err_cat] += 1

print("\n" + "="*70)
print("1. OVERALL EXECUTION & IP SUMMARY")
print("="*70)
total_ips = len(ip_stats)
working_ips = [ip for ip, d in ip_stats.items() if d["success"] > 0]
zero_success_ips = [ip for ip, d in ip_stats.items() if d["success"] == 0]
total_proxy_success = sum(d["success"] for d in ip_stats.values())
total_proxy_attempts = sum(d["success"] + d["fail"] for d in ip_stats.values())

print(f"Total Unique IPs Seen in Log: {total_ips}")
print(f"IPs with >= 1 Success:        {len(working_ips)} ({len(working_ips)/total_ips*100:.1f}%)")
print(f"IPs with 0 Successes:         {len(zero_success_ips)} ({len(zero_success_ips)/total_ips*100:.1f}%)")
print(f"Total Proxy Successes:        {total_proxy_success}")
print(f"Total Direct Successes:       {direct_success}")
print(f"Total Direct 429 Hits:        {direct_429}")
print(f"Total Direct Other Fails:     {direct_fail}")

print("\n" + "="*70)
print("2. TOP PERFORMING PROXY IPs (The MVPs)")
print("="*70)
sorted_top_ips = sorted(working_ips, key=lambda ip: ip_stats[ip]["success"], reverse=True)

header = f"{'Proxy IP:Port':25s} | {'Country':7s} | {'Success':7s} | {'Fail':5s} | {'Win %':6s} | {'Max Streak':10s} | {'Chars Collected':15s}"
print(header)
print("-" * len(header))

for ip in sorted_top_ips[:25]:
    d = ip_stats[ip]
    ctry = ",".join(d["country"]) if d["country"] else "?"
    tot = d["success"] + d["fail"]
    win_pct = f"{d['success']/tot*100:.1f}%"
    print(f"{ip:25s} | {ctry:7s} | {d['success']:7d} | {d['fail']:5d} | {win_pct:6s} | {d['streak_max']:10d} | {d['chars_collected']:15,d}")

print("\n" + "="*70)
print("3. FAILURE REASONS BREAKDOWN (Why proxies fail)")
print("="*70)
total_errs = sum(all_error_types.values())
for err, cnt in all_error_types.most_common(15):
    print(f"  {err:35s}: {cnt:6d} ({cnt/total_errs*100:5.1f}%)")

print("\n" + "="*70)
print("4. PORT ANALYSIS (Which ports actually work vs fail)")
print("="*70)
all_ports = set(successful_ports.keys()) | set(failed_ports.keys())
sorted_ports = sorted(all_ports, key=lambda p: successful_ports[p], reverse=True)
print(f"{'Port':8s} | {'Successes':10s} | {'Failures':10s} | {'Success Rate':12s}")
print("-" * 46)
for p in sorted_ports[:15]:
    s = successful_ports[p]
    f = failed_ports[p]
    tot = s + f
    rate = f"{s/tot*100:.1f}%" if tot > 0 else "0.0%"
    print(f"{p:8s} | {s:10d} | {f:10d} | {rate:12s}")
