"""Serviço do Playground Científico Livre (NS-3/5G-LENA, PyTorch RL, Open RAN Pareto)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import deepcopy
import json
import math
import re
from typing import Any

from app.services.sandbox_runner import (
    MAX_EXTRA_RO_FILES,
    MAX_OUTPUT_BYTES,
    SandboxRunner,
    SandboxTestCase,
    _truncate_utf8,
    validate_extra_ro_files,
)

DEFAULT_PLAYGROUND_TIMEOUT_SECONDS = 10
DEFAULT_PLAYGROUND_MEMORY_LIMIT_MB = 384
MAX_PLAYGROUND_CODE_CHARS = 200_000
MAX_PLAYGROUND_CHARTS = 16
ALLOWED_CHART_TYPES = frozenset({"ecdf", "training_curve", "pareto", "bar"})

_CHART_BLOCK_RE = re.compile(
    r"(?:^|\r?\n)__PRA_CHART_JSON__[ \t]*\r?\n(.*?)\r?\n__PRA_CHART_END__[ \t]*(?=\r?\n|$)",
    re.DOTALL,
)


def _reject_non_finite_constant(token: str) -> Any:
    raise ValueError(f"Constante JSON não finita não suportada: {token!r}")


def _to_finite_float(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    val = float(value)
    return val if math.isfinite(val) else None


def _normalize_chart_point(raw_point: Any, chart_type: str) -> dict[str, Any] | None:
    if not isinstance(raw_point, Mapping):
        return None

    raw_x = raw_point.get("x")
    raw_y = raw_point.get("y")
    y_val = _to_finite_float(raw_y)
    if y_val is None:
        return None

    x_val: float | str | None = _to_finite_float(raw_x)
    if x_val is None and chart_type == "bar" and isinstance(raw_x, str) and raw_x.strip():
        x_val = raw_x.strip()
    if x_val is None:
        return None

    point: dict[str, Any] = {"x": x_val, "y": y_val}
    if "label" in raw_point and raw_point["label"] is not None:
        point["label"] = str(raw_point["label"])
    if "pareto" in raw_point and isinstance(raw_point["pareto"], bool):
        point["pareto"] = raw_point["pareto"]
    return point


def _normalize_chart_marker(raw_marker: Any) -> dict[str, Any] | None:
    if not isinstance(raw_marker, Mapping):
        return None
    x_val = _to_finite_float(raw_marker.get("x"))
    y_val = _to_finite_float(raw_marker.get("y"))
    if x_val is None and y_val is None:
        return None
    marker: dict[str, Any] = {"label": str(raw_marker.get("label") or "")}
    if x_val is not None:
        marker["x"] = x_val
    if y_val is not None:
        marker["y"] = y_val
    return marker


def _normalize_chart_payload(raw_obj: Any, idx: int) -> dict[str, Any] | None:
    if not isinstance(raw_obj, Mapping):
        return None

    chart_type = raw_obj.get("type")
    if not isinstance(chart_type, str) or chart_type not in ALLOWED_CHART_TYPES:
        return None

    raw_series = raw_obj.get("series")
    if not isinstance(raw_series, list) or not raw_series:
        return None

    series_out: list[dict[str, Any]] = []
    for s_idx, item in enumerate(raw_series):
        if not isinstance(item, Mapping):
            continue
        raw_points = item.get("points")
        if not isinstance(raw_points, list):
            continue
        points = [
            pt
            for pt in (_normalize_chart_point(p, chart_type) for p in raw_points)
            if pt is not None
        ]
        if not points:
            continue
        series_out.append(
            {
                "name": str(item.get("name") or f"Série {s_idx + 1}"),
                "points": points,
            }
        )

    if not series_out:
        return None

    chart: dict[str, Any] = {
        "id": str(raw_obj.get("id") or f"chart-{idx + 1}"),
        "type": chart_type,
        "title": str(raw_obj.get("title") or ""),
        "x_label": str(raw_obj.get("x_label") or ""),
        "y_label": str(raw_obj.get("y_label") or ""),
        "series": series_out,
    }

    raw_markers = raw_obj.get("markers")
    if isinstance(raw_markers, list):
        markers = [
            m for m in (_normalize_chart_marker(item) for item in raw_markers) if m is not None
        ]
        if markers:
            chart["markers"] = markers

    raw_sla = raw_obj.get("sla_threshold")
    if isinstance(raw_sla, Mapping):
        sla_norm = _normalize_chart_marker(raw_sla)
        if sla_norm is not None:
            chart["sla_threshold"] = sla_norm

    return chart


def extract_charts_from_stdout(stdout: str) -> tuple[str, list[dict[str, Any]]]:
    """Extrai blocos JSON de gráficos de stdout e remove os blocos brutos do texto exibido."""
    if not stdout:
        return "", []

    charts: list[dict[str, Any]] = []
    kept_parts: list[str] = []
    cursor = 0

    for match in _CHART_BLOCK_RE.finditer(stdout):
        segment = stdout[cursor : match.start()]
        if kept_parts:
            prev = kept_parts[-1]
            if (not prev or prev.endswith("\n")) and segment.startswith(("\r\n", "\n")):
                segment = segment[2:] if segment.startswith("\r\n") else segment[1:]
        elif segment == "" and not kept_parts:
            pass
        kept_parts.append(segment)
        cursor = match.end()

        if len(charts) < MAX_PLAYGROUND_CHARTS:
            raw_json = match.group(1).strip()
            if raw_json:
                try:
                    parsed = json.loads(
                        raw_json,
                        parse_constant=_reject_non_finite_constant,
                    )
                except (ValueError, json.JSONDecodeError):
                    parsed = None
                if parsed is not None:
                    normalized = _normalize_chart_payload(parsed, len(charts))
                    if normalized is not None:
                        charts.append(normalized)

    tail = stdout[cursor:]
    if kept_parts:
        prev = "".join(kept_parts)
        if (not prev or prev.endswith("\n")) and tail.startswith(("\r\n", "\n")):
            tail = tail[2:] if tail.startswith("\r\n") else tail[1:]
    kept_parts.append(tail)

    cleaned_stdout = "".join(kept_parts)
    return cleaned_stdout, charts


_SAMPLE_RX_PACKET_TRACE = """% time cellId bwpId rnti tbSize mcs rv SINRdB corrupted
0.010 1 0 1 1280 22 0 19.40 0
0.012 1 0 1 1280 22 0 18.10 0
0.014 1 0 1 1280 21 0 15.60 0
0.016 1 0 1 1280 22 0 21.80 0
0.018 1 0 1 1280 20 0 13.20 0
0.020 1 0 1 1280 18 1 8.40 1
0.022 1 0 1 1280 22 0 20.50 0
0.024 1 0 1 1280 21 0 17.30 0
0.026 1 0 2 960 17 0 14.10 0
0.028 1 0 2 960 16 0 12.70 0
0.030 1 0 2 960 15 0 10.90 0
0.032 1 0 2 960 14 1 6.20 1
0.034 1 0 2 960 17 0 15.80 0
0.036 1 0 2 960 16 0 13.50 0
0.038 1 0 2 960 18 0 16.40 0
0.040 1 0 2 960 17 0 14.90 0
0.011 2 0 3 640 11 0 7.80 0
0.013 2 0 3 640 10 0 5.40 0
0.015 2 0 3 640 8 1 1.20 1
0.017 2 0 3 640 12 0 9.60 0
0.019 2 0 3 640 9 1 -0.80 1
0.021 2 0 3 640 11 0 6.90 0
0.023 2 0 3 640 10 0 4.50 0
0.025 2 0 3 640 7 1 -1.50 1
0.027 2 0 4 512 9 0 4.80 0
0.029 2 0 4 512 8 0 3.10 0
0.031 2 0 4 512 6 1 -2.40 1
0.033 2 0 4 512 10 0 6.50 0
0.035 2 0 4 512 9 0 5.10 0
0.037 2 0 4 512 7 1 0.40 1
0.039 2 0 4 512 11 0 8.20 0
0.041 2 0 4 512 9 0 5.90 0
"""

_CODE_RX_PACKET_TRACE = '''"""Parser de RxPacketTrace.txt (5G-LENA/NS-3): SINR Linear-Antes-de-dB, BLER e ECDF."""

import json
import math
from pathlib import Path
import numpy as np

trace_path = Path("/workspace/traces/RxPacketTrace.txt")
lines = [
    ln.strip()
    for ln in trace_path.read_text(encoding="utf-8").splitlines()
    if ln.strip() and not ln.strip().startswith("#")
]

headers = lines[0].lstrip("%").strip().split()
col = {name: i for i, name in enumerate(headers)}
cell_key = "cellId" if "cellId" in col else "CellId"
rnti_key = "rnti" if "rnti" in col else "RNTI"
sinr_key = "SINRdB" if "SINRdB" in col else "SINR(dB)"
corr_key = "corrupted" if "corrupted" in col else "corrupt"

records = []
for row in lines[1:]:
    parts = row.split()
    if len(parts) != len(headers):
        continue
    sinr_db = float(parts[col[sinr_key]])
    records.append(
        {
            "time": float(parts[col["time"]]),
            "cell_id": int(parts[col[cell_key]]),
            "rnti": int(parts[col[rnti_key]]),
            "tb_size": int(parts[col["tbSize"]]),
            "mcs": int(parts[col["mcs"]]),
            "sinr_db": sinr_db,
            "sinr_lin": 10.0 ** (sinr_db / 10.0),
            "corrupted": int(parts[col[corr_key]]),
        }
    )

groups: dict[tuple[int, int], list[dict]] = {}
by_cell: dict[int, list[float]] = {}
for rec in records:
    groups.setdefault((rec["cell_id"], rec["rnti"]), []).append(rec)
    by_cell.setdefault(rec["cell_id"], []).append(rec["sinr_db"])

print(f"Total de TBs analisados: {len(records)} | Células: {sorted(by_cell)}")
print("-" * 78)
print(f"{'Cell':>4} {'RNTI':>4} {'Pkts':>5} {'BLER':>8} {'MCS':>6} {'SINR(Lin->dB)':>14} {'SINR(Ingênuo)':>14}")
print("-" * 78)

bler_points = []
for (cell_id, rnti), items in sorted(groups.items()):
    mean_lin = sum(x["sinr_lin"] for x in items) / len(items)
    sinr_lin_db = 10.0 * math.log10(max(mean_lin, 1e-12))
    sinr_naive_db = sum(x["sinr_db"] for x in items) / len(items)
    bler = sum(x["corrupted"] for x in items) / len(items)
    mean_mcs = sum(x["mcs"] for x in items) / len(items)
    print(
        f"{cell_id:>4} {rnti:>4} {len(items):>5} {bler:>7.1%} {mean_mcs:>6.1f} "
        f"{sinr_lin_db:>13.2f} dB {sinr_naive_db:>13.2f} dB"
    )
    bler_points.append({"x": f"C{cell_id}-R{rnti}", "y": round(bler * 100.0, 2), "label": f"SINR {sinr_lin_db:.1f} dB"})

all_sinr = sorted(r["sinr_db"] for r in records)
p10 = float(np.percentile(all_sinr, 10))
p50 = float(np.percentile(all_sinr, 50))

ecdf_series = []
for cell_id in sorted(by_cell):
    vals = sorted(by_cell[cell_id])
    n = len(vals)
    pts = [{"x": round(v, 3), "y": round((i + 1) / n, 4)} for i, v in enumerate(vals)]
    ecdf_series.append({"name": f"Cell {cell_id}", "points": pts})

ecdf_chart = {
    "id": "sinr-ecdf",
    "type": "ecdf",
    "title": "ECDF de SINR (dB) por Célula — 5G-LENA RxPacketTrace",
    "x_label": "SINR (dB)",
    "y_label": "Probabilidade Acumulada F(x)",
    "series": ecdf_series,
    "markers": [
        {"label": f"P10 ({p10:.1f} dB)", "x": round(p10, 2)},
        {"label": f"P50 ({p50:.1f} dB)", "x": round(p50, 2)},
    ],
}

bler_chart = {
    "id": "bler-per-ue",
    "type": "bar",
    "title": "BLER (%) por Par (CellId, RNTI)",
    "x_label": "Par CellId-RNTI",
    "y_label": "BLER (%)",
    "series": [{"name": "BLER (%)", "points": bler_points}],
}

print("\\n__PRA_CHART_JSON__\\n" + json.dumps(ecdf_chart) + "\\n__PRA_CHART_END__\\n")
print("\\n__PRA_CHART_JSON__\\n" + json.dumps(bler_chart) + "\\n__PRA_CHART_END__\\n")
'''

_SAMPLE_DL_RLC_STATS = """% start end CellId IMSI RNTI LCID TxBytes RxBytes delay
0.00 0.10 1 1 1 1 12000 12000 0.0014
0.10 0.20 1 1 1 1 14000 14000 0.0019
0.20 0.30 1 1 1 1 13500 13500 0.0022
0.30 0.40 1 1 1 1 15000 14800 0.0031
0.40 0.50 1 1 1 1 16000 15600 0.0048
0.50 0.60 1 1 1 1 14500 14500 0.0017
0.60 0.70 1 1 1 1 17000 16200 0.0086
0.70 0.80 1 1 1 1 18000 17100 0.0114
0.80 0.90 1 1 1 1 15500 15500 0.0025
0.90 1.00 1 1 1 1 14000 14000 0.0018
0.00 0.10 1 2 2 1 11000 11000 0.0021
0.10 0.20 1 2 2 1 12500 12500 0.0029
0.20 0.30 1 2 2 1 13000 12800 0.0042
0.30 0.40 1 2 2 1 14000 13600 0.0067
0.40 0.50 1 2 2 1 15500 14900 0.0094
0.50 0.60 1 2 2 1 16000 15000 0.0128
0.60 0.70 1 2 2 1 13500 13500 0.0034
0.70 0.80 1 2 2 1 12000 12000 0.0023
0.80 0.90 1 2 2 1 13200 13200 0.0038
0.90 1.00 1 2 2 1 12800 12800 0.0027
0.00 0.10 2 3 3 3 95000 92000 0.0065
0.10 0.20 2 3 3 3 102000 98000 0.0082
0.20 0.30 2 3 3 3 110000 104000 0.0115
0.30 0.40 2 3 3 3 115000 108000 0.0149
0.40 0.50 2 3 3 3 120000 112000 0.0184
0.50 0.60 2 3 3 3 108000 103000 0.0121
0.60 0.70 2 3 3 3 98000 95000 0.0079
0.70 0.80 2 3 3 3 104000 99000 0.0096
0.80 0.90 2 3 3 3 112000 106000 0.0138
0.90 1.00 2 3 3 3 125000 116000 0.0217
"""

_CODE_DL_RLC_LATENCY = '''"""Parser de DlRlcStats.txt (5G-LENA/NS-3): latência P50/P95/P99, throughput e SLA URLLC."""

import json
from pathlib import Path
import numpy as np

SLA_URLLC_MS = 10.0

rlc_path = Path("/workspace/traces/DlRlcStats.txt")
lines = [
    ln.strip()
    for ln in rlc_path.read_text(encoding="utf-8").splitlines()
    if ln.strip() and not ln.strip().startswith("#")
]

headers = lines[0].lstrip("%").strip().split()
col = {name: i for i, name in enumerate(headers)}

rows = []
for ln in lines[1:]:
    parts = ln.split()
    if len(parts) != len(headers):
        continue
    rows.append(
        {
            "start": float(parts[col["start"]]),
            "end": float(parts[col["end"]]),
            "cell_id": int(parts[col["CellId"]]),
            "rnti": int(parts[col["RNTI"]]),
            "lcid": int(parts[col["LCID"]]),
            "rx_bytes": int(parts[col["RxBytes"]]),
            "delay_ms": float(parts[col["delay"]]) * 1000.0,
        }
    )

by_lcid: dict[int, list[dict]] = {}
for r in rows:
    by_lcid.setdefault(r["lcid"], []).append(r)

print(f"Janelas RLC carregadas: {len(rows)} | SLA URLLC: <= {SLA_URLLC_MS:.1f} ms")
print("-" * 76)
print(f"{'Fluxo':<16} {'Thp (Mbps)':>11} {'P50 (ms)':>9} {'P95 (ms)':>9} {'P99 (ms)':>9} {'Viol. SLA':>10}")
print("-" * 76)

series = []
for lcid in sorted(by_lcid):
    items = by_lcid[lcid]
    label = f"LCID {lcid} ({'URLLC' if lcid == 1 else 'eMBB'})"
    delays = sorted(x["delay_ms"] for x in items)
    duration = max(x["end"] for x in items) - min(x["start"] for x in items)
    thp_mbps = (8.0 * sum(x["rx_bytes"] for x in items)) / (max(duration, 1e-9) * 1e6)
    p50, p95, p99 = [float(v) for v in np.percentile(delays, [50, 95, 99])]
    viol_rate = sum(1 for d in delays if d > SLA_URLLC_MS) / len(delays)
    print(f"{label:<16} {thp_mbps:>11.3f} {p50:>9.2f} {p95:>9.2f} {p99:>9.2f} {viol_rate:>9.1%}")
    n = len(delays)
    series.append(
        {
            "name": label,
            "points": [{"x": round(d, 3), "y": round((i + 1) / n, 4)} for i, d in enumerate(delays)],
        }
    )

all_delays = [r["delay_ms"] for r in rows]
gp50, gp95, gp99 = [float(v) for v in np.percentile(all_delays, [50, 95, 99])]

chart = {
    "id": "rlc-latency-ecdf",
    "type": "ecdf",
    "title": "ECDF de Latência RLC (ms) vs. Limiar SLA URLLC",
    "x_label": "Latência RLC (ms)",
    "y_label": "Probabilidade Acumulada F(x)",
    "series": series,
    "markers": [
        {"label": f"P50 ({gp50:.2f} ms)", "x": round(gp50, 3)},
        {"label": f"P95 ({gp95:.2f} ms)", "x": round(gp95, 3)},
        {"label": f"P99 ({gp99:.2f} ms)", "x": round(gp99, 3)},
    ],
    "sla_threshold": {"label": f"SLA {SLA_URLLC_MS:.0f} ms", "x": SLA_URLLC_MS},
}

print("\\n__PRA_CHART_JSON__\\n" + json.dumps(chart) + "\\n__PRA_CHART_END__\\n")
'''

_SAMPLE_RL_CONFIG = json.dumps(
    {
        "seed": 42,
        "episodes": 75,
        "steps_per_episode": 16,
        "learning_rate": 0.015,
        "gamma": 0.95,
        "total_prbs": 50,
        "urllc_sla_ms": 10.0,
        "base_traffic_load": 0.62,
    },
    indent=2,
)

_CODE_PYTORCH_RL_CURVES = '''"""Treino rápido REINFORCE em PyTorch/NumPy para Slicing 5G com curva de Loss e Recompensa."""

import json
from pathlib import Path
import numpy as np
import torch
import torch.nn as nn

cfg = json.loads(Path("/workspace/traces/rl_env_config.json").read_text(encoding="utf-8"))
seed = int(cfg["seed"])
episodes = int(cfg["episodes"])
steps_per_ep = int(cfg["steps_per_episode"])
lr = float(cfg["learning_rate"])
gamma = float(cfg["gamma"])
sla_ms = float(cfg["urllc_sla_ms"])
base_load = float(cfg["base_traffic_load"])

torch.manual_seed(seed)
rng = np.random.default_rng(seed)

# Perfis de alocacao (URLLC_PRB_share, eMBB_PRB_share)
profiles = [(0.16, 0.72), (0.28, 0.60), (0.40, 0.48), (0.54, 0.34)]

policy = nn.Sequential(
    nn.Linear(4, 32),
    nn.ReLU(),
    nn.Linear(32, len(profiles)),
)
optimizer = torch.optim.Adam(policy.parameters(), lr=lr)

rewards_history = []
ema_history = []
loss_history = []
ema_val = None

print(f"Iniciando treino REINFORCE ({episodes} episódios, seed={seed})...")
for ep in range(1, episodes + 1):
    u_load = float(np.clip(base_load + rng.uniform(-0.20, 0.25), 0.20, 0.95))
    e_load = float(np.clip(0.65 + rng.uniform(-0.20, 0.20), 0.25, 0.95))
    sinr_norm = float(rng.uniform(0.45, 0.90))
    u_delay = 2.0 + 6.5 * u_load

    log_probs = []
    ep_rewards = []

    for _ in range(steps_per_ep):
        state = torch.tensor(
            [u_load, e_load, sinr_norm, min(2.0, u_delay / sla_ms)],
            dtype=torch.float32,
        )
        logits = policy(state)
        dist = torch.distributions.Categorical(logits=logits)
        action = dist.sample()
        log_probs.append(dist.log_prob(action))

        u_share, e_share = profiles[int(action.item())]
        u_cap = u_share * (0.65 + 0.65 * sinr_norm) * 1.15
        e_cap = e_share * (0.55 + 0.85 * sinr_norm) * 1.35

        u_deficit = max(0.0, u_load - u_cap)
        u_delay = 1.6 + 22.0 * u_deficit + 2.5 * u_load
        thp = min(u_load, u_cap) * 15.0 + min(e_load, e_cap) * 60.0
        sla_pen = 3.2 if u_delay > sla_ms else 0.0
        reward = (thp / 22.0) - sla_pen - 0.12 * u_delay
        ep_rewards.append(float(reward))

        u_load = float(np.clip(0.58 * u_load + rng.uniform(0.10, 0.42), 0.15, 0.96))
        e_load = float(np.clip(0.60 * e_load + rng.uniform(0.10, 0.35), 0.20, 0.96))
        sinr_norm = float(np.clip(sinr_norm + rng.normal(0.0, 0.05), 0.35, 0.98))

    # Retornos descontados normalizados
    returns = []
    acc = 0.0
    for r in reversed(ep_rewards):
        acc = r + gamma * acc
        returns.insert(0, acc)
    ret_t = torch.tensor(returns, dtype=torch.float32)
    ret_norm = (ret_t - ret_t.mean()) / (ret_t.std(unbiased=False) + 1e-6)

    loss = -torch.stack([lp * g for lp, g in zip(log_probs, ret_norm)]).mean()
    optimizer.zero_grad()
    loss.backward()
    optimizer.step()

    mean_rew = float(np.mean(ep_rewards))
    ema_val = mean_rew if ema_val is None else (0.15 * mean_rew + 0.85 * ema_val)
    rewards_history.append(mean_rew)
    ema_history.append(ema_val)
    loss_history.append(float(loss.item()))

    if ep == 1 or ep % 15 == 0 or ep == episodes:
        print(f"Ep {ep:>3}/{episodes} | Reward={mean_rew:>6.3f} | EMA={ema_val:>6.3f} | Loss={loss.item():>7.4f}")

reward_chart = {
    "id": "rl-reward-curve",
    "type": "training_curve",
    "title": "Curva de Recompensa Média por Episódio (PyTorch REINFORCE)",
    "x_label": "Episódio",
    "y_label": "Recompensa Média por Step",
    "series": [
        {
            "name": "Recompensa Episódio",
            "points": [{"x": i + 1, "y": round(v, 4)} for i, v in enumerate(rewards_history)],
        },
        {
            "name": "Média Móvel (EMA)",
            "points": [{"x": i + 1, "y": round(v, 4)} for i, v in enumerate(ema_history)],
        },
    ],
}

loss_chart = {
    "id": "rl-loss-curve",
    "type": "training_curve",
    "title": "Curva de Loss de Política (PyTorch REINFORCE)",
    "x_label": "Episódio",
    "y_label": "Policy Gradient Loss",
    "series": [
        {
            "name": "Policy Loss",
            "points": [{"x": i + 1, "y": round(v, 5)} for i, v in enumerate(loss_history)],
        }
    ],
}

print("\\n__PRA_CHART_JSON__\\n" + json.dumps(reward_chart) + "\\n__PRA_CHART_END__\\n")
print("\\n__PRA_CHART_JSON__\\n" + json.dumps(loss_chart) + "\\n__PRA_CHART_END__\\n")
'''

_SAMPLE_ORAN_POLICIES = """policy_id,strategy,prb_urllc,tx_power_dbm,throughput_mbps,latency_p95_ms,power_w
P01-Static-Low,static,8,38.0,44.2,15.8,112.0
P02-Static-Mid,static,12,41.0,56.5,11.4,136.0
P03-Static-High,static,16,43.0,63.0,8.9,168.0
P04-Energy-Sleep1,energy_first,10,36.0,48.5,13.6,96.0
P05-Energy-Sleep2,energy_first,12,37.5,53.8,10.7,104.0
P06-Energy-Opt,energy_first,14,38.5,58.9,9.4,114.0
P07-QoS-Guard1,qos_first,20,42.5,67.4,5.8,162.0
P08-QoS-Guard2,qos_first,22,43.0,66.2,4.9,172.0
P09-QoS-Overprov,qos_first,26,43.0,60.1,4.6,178.0
P10-RL-Knee,rl_balanced,18,40.0,69.8,6.7,128.0
P11-RL-HighThp,rl_balanced,16,42.0,73.5,7.8,148.0
P12-RL-Eco,rl_balanced,15,39.0,64.2,8.1,116.0
P13-RL-UltraLow,rl_balanced,21,41.0,68.1,5.2,144.0
P14-Subopt-A,heuristic,12,42.0,55.0,11.9,152.0
P15-Subopt-B,heuristic,18,43.0,63.4,7.9,170.0
P16-Subopt-C,heuristic,14,41.5,57.2,10.2,149.0
"""

_CODE_ORAN_PARETO = '''"""Análise de Fronteira de Pareto Open RAN: Throughput (Mbps) vs. Latência P95 (ms) vs. Energia (W)."""

import csv
import json
from pathlib import Path

SLA_P95_MS = 10.0

rows = []
with Path("/workspace/traces/oran_policies.csv").open("r", encoding="utf-8") as fh:
    for item in csv.DictReader(fh):
        rows.append(
            {
                "policy_id": item["policy_id"],
                "strategy": item["strategy"],
                "throughput_mbps": float(item["throughput_mbps"]),
                "latency_p95_ms": float(item["latency_p95_ms"]),
                "power_w": float(item["power_w"]),
            }
        )

# Dominancia de Pareto 3D: maximizar throughput, minimizar latency_p95 e minimizar power_w
for cand in rows:
    dominated = False
    for other in rows:
        if other is cand:
            continue
        no_worse = (
            other["throughput_mbps"] >= cand["throughput_mbps"]
            and other["latency_p95_ms"] <= cand["latency_p95_ms"]
            and other["power_w"] <= cand["power_w"]
        )
        strictly_better = (
            other["throughput_mbps"] > cand["throughput_mbps"]
            or other["latency_p95_ms"] < cand["latency_p95_ms"]
            or other["power_w"] < cand["power_w"]
        )
        if no_worse and strictly_better:
            dominated = True
            break
    cand["pareto"] = not dominated

pareto_pts = sorted([r for r in rows if r["pareto"]], key=lambda r: r["latency_p95_ms"])
dominated_pts = sorted([r for r in rows if not r["pareto"]], key=lambda r: r["latency_p95_ms"])

print(f"Políticas avaliadas: {len(rows)} | Pareto-ótimas (3D): {len(pareto_pts)} | SLA P95 <= {SLA_P95_MS:.1f} ms")
print("-" * 74)
print(f"{'Política':<18} {'Estratégia':<12} {'Thp (Mbps)':>10} {'P95 (ms)':>9} {'Energia':>9} {'Status':>10}")
print("-" * 74)
for r in sorted(rows, key=lambda x: (not x["pareto"], x["latency_p95_ms"])):
    status = "PARETO" if r["pareto"] else "dominada"
    print(
        f"{r['policy_id']:<18} {r['strategy']:<12} "
        f"{r['throughput_mbps']:>10.1f} {r['latency_p95_ms']:>9.2f} {r['power_w']:>8.1f}W {status:>10}"
    )

lat_pareto_chart = {
    "id": "oran-pareto-latency-throughput",
    "type": "pareto",
    "title": "Fronteira de Pareto Open RAN: Throughput vs. Latência P95",
    "x_label": "Latência P95 (ms)",
    "y_label": "Throughput Agregado (Mbps)",
    "series": [
        {
            "name": "Fronteira Pareto-Ótima",
            "points": [
                {
                    "x": r["latency_p95_ms"],
                    "y": r["throughput_mbps"],
                    "label": f"{r['policy_id']} ({r['power_w']:.0f} W)",
                    "pareto": True,
                }
                for r in pareto_pts
            ],
        },
        {
            "name": "Políticas Dominadas",
            "points": [
                {
                    "x": r["latency_p95_ms"],
                    "y": r["throughput_mbps"],
                    "label": f"{r['policy_id']} ({r['power_w']:.0f} W)",
                    "pareto": False,
                }
                for r in dominated_pts
            ],
        },
    ],
    "sla_threshold": {"label": f"SLA {SLA_P95_MS:.0f} ms", "x": SLA_P95_MS},
}

energy_pareto_chart = {
    "id": "oran-pareto-energy-throughput",
    "type": "pareto",
    "title": "Trade-off Open RAN: Throughput vs. Consumo de Energia (W)",
    "x_label": "Consumo de Energia (W)",
    "y_label": "Throughput Agregado (Mbps)",
    "series": [
        {
            "name": "Fronteira Pareto-Ótima",
            "points": [
                {
                    "x": r["power_w"],
                    "y": r["throughput_mbps"],
                    "label": f"{r['policy_id']} (P95={r['latency_p95_ms']:.1f} ms)",
                    "pareto": True,
                }
                for r in sorted(pareto_pts, key=lambda item: item["power_w"])
            ],
        },
        {
            "name": "Políticas Dominadas",
            "points": [
                {
                    "x": r["power_w"],
                    "y": r["throughput_mbps"],
                    "label": f"{r['policy_id']} (P95={r['latency_p95_ms']:.1f} ms)",
                    "pareto": False,
                }
                for r in sorted(dominated_pts, key=lambda item: item["power_w"])
            ],
        },
    ],
}

print("\\n__PRA_CHART_JSON__\\n" + json.dumps(lat_pareto_chart) + "\\n__PRA_CHART_END__\\n")
print("\\n__PRA_CHART_JSON__\\n" + json.dumps(energy_pareto_chart) + "\\n__PRA_CHART_END__\\n")
'''


PLAYGROUND_TEMPLATES: list[dict[str, Any]] = [
    {
        "id": "ns3-rx-packet-trace",
        "title": "5G-LENA RxPacketTrace: SINR Linear-Antes-de-dB & BLER",
        "category": "NS-3 / 5G-LENA PHY",
        "description": (
            "Faz parse de RxPacketTrace.txt convertendo SINRdB para escala linear antes "
            "da agregação média, calcula BLER por par (CellId, RNTI) e emite gráfico ECDF de SINR."
        ),
        "code": _CODE_RX_PACKET_TRACE,
        "sample_files": [{"name": "RxPacketTrace.txt", "content": _SAMPLE_RX_PACKET_TRACE}],
        "timeout_seconds": 8,
        "memory_limit_mb": 256,
    },
    {
        "id": "ns3-dl-rlc-latency",
        "title": "5G-LENA DlRlcStats: Latência P50/P95/P99 & SLA URLLC",
        "category": "NS-3 / 5G-LENA RLC",
        "description": (
            "Analisa DlRlcStats.txt calculando latência P50, P95, P99, throughput RLC (Mbps) "
            "e taxa de violação de SLA URLLC com gráfico ECDF e limiar de 10 ms."
        ),
        "code": _CODE_DL_RLC_LATENCY,
        "sample_files": [{"name": "DlRlcStats.txt", "content": _SAMPLE_DL_RLC_STATS}],
        "timeout_seconds": 8,
        "memory_limit_mb": 256,
    },
    {
        "id": "pytorch-rl-curves",
        "title": "PyTorch REINFORCE: Curvas de Loss & Recompensa de Slicing 5G",
        "category": "PyTorch / Deep RL",
        "description": (
            "Executa simulação rápida de aprendizado por reforço (REINFORCE em PyTorch/NumPy) "
            "parametrizada via rl_env_config.json e emite curvas de recompensa e loss por episódio."
        ),
        "code": _CODE_PYTORCH_RL_CURVES,
        "sample_files": [{"name": "rl_env_config.json", "content": _SAMPLE_RL_CONFIG}],
        "timeout_seconds": 12,
        "memory_limit_mb": 512,
    },
    {
        "id": "oran-pareto-frontier",
        "title": "Open RAN RIC: Fronteira de Pareto (Throughput vs. Latência P95 vs. Energia)",
        "category": "Open RAN / Multi-Objetivo",
        "description": (
            "Identifica políticas Pareto-ótimas entre Throughput (Mbps), Latência P95 (ms) e "
            "Consumo de Energia (W) a partir de oran_policies.csv, gerando gráficos pareto."
        ),
        "code": _CODE_ORAN_PARETO,
        "sample_files": [{"name": "oran_policies.csv", "content": _SAMPLE_ORAN_POLICIES}],
        "timeout_seconds": 8,
        "memory_limit_mb": 384,
    },
]


def get_playground_templates() -> list[dict[str, Any]]:
    """Retorna cópia profunda dos templates científicos do playground."""
    return deepcopy(PLAYGROUND_TEMPLATES)


def prepare_playground_files(
    files: Sequence[Mapping[str, Any] | Any] | Mapping[str, str | bytes] | None,
) -> dict[str, bytes]:
    """Converte e valida arquivos de entrada do playground para montagem read-only."""
    if files is None:
        return {}

    raw_bytes_map: dict[str, bytes] = {}
    if isinstance(files, Mapping):
        for raw_name, raw_content in files.items():
            if not isinstance(raw_name, str):
                raise ValueError("Nome de arquivo deve ser string.")
            if isinstance(raw_content, (bytes, bytearray)):
                content_bytes = bytes(raw_content)
            elif isinstance(raw_content, str):
                try:
                    content_bytes = raw_content.encode("utf-8")
                except UnicodeEncodeError as exc:
                    raise ValueError(
                        f"Conteúdo UTF-8 inválido no arquivo {raw_name!r}."
                    ) from exc
            else:
                raise ValueError(
                    f"Conteúdo do arquivo {raw_name!r} deve ser string ou bytes."
                )
            raw_bytes_map[raw_name] = content_bytes
    else:
        if len(files) > MAX_EXTRA_RO_FILES:
            raise ValueError(
                f"Máximo de {MAX_EXTRA_RO_FILES} arquivos permitidos por execução (recebidos {len(files)})."
            )
        for item in files:
            if isinstance(item, Mapping):
                raw_name = item.get("name")
                raw_content = item.get("content", "")
            else:
                raw_name = getattr(item, "name", None)
                raw_content = getattr(item, "content", "")

            if not isinstance(raw_name, str):
                raise ValueError("Nome de arquivo deve ser string.")
            if raw_name in raw_bytes_map:
                raise ValueError(f"Nome de arquivo duplicado: {raw_name!r}.")

            if isinstance(raw_content, (bytes, bytearray)):
                content_bytes = bytes(raw_content)
            elif isinstance(raw_content, str):
                try:
                    content_bytes = raw_content.encode("utf-8")
                except UnicodeEncodeError as exc:
                    raise ValueError(
                        f"Conteúdo UTF-8 inválido no arquivo {raw_name!r}."
                    ) from exc
            else:
                raise ValueError(
                    f"Conteúdo do arquivo {raw_name!r} deve ser string ou bytes."
                )
            raw_bytes_map[raw_name] = content_bytes

    return validate_extra_ro_files(raw_bytes_map)


def run_playground_code(
    runner: SandboxRunner,
    *,
    code: str,
    files: Sequence[Mapping[str, Any] | Any] | Mapping[str, str | bytes] | None = None,
    timeout_seconds: int = DEFAULT_PLAYGROUND_TIMEOUT_SECONDS,
    memory_limit_mb: int = DEFAULT_PLAYGROUND_MEMORY_LIMIT_MB,
) -> dict[str, Any]:
    """Executa script científico livre no sandbox isolado com traces read-only e extrai gráficos."""
    if not isinstance(code, str) or len(code) < 1 or len(code) > MAX_PLAYGROUND_CODE_CHARS:
        raise ValueError(
            f"O código deve ter entre 1 e {MAX_PLAYGROUND_CODE_CHARS} caracteres."
        )
    if (
        isinstance(timeout_seconds, bool)
        or not isinstance(timeout_seconds, int)
        or not (1 <= timeout_seconds <= 15)
    ):
        raise ValueError("timeout_seconds deve ser inteiro entre 1 e 15.")
    if (
        isinstance(memory_limit_mb, bool)
        or not isinstance(memory_limit_mb, int)
        or not (128 <= memory_limit_mb <= 768)
    ):
        raise ValueError("memory_limit_mb deve ser inteiro entre 128 e 768.")

    extra_ro_files = prepare_playground_files(files)
    tests = [
        SandboxTestCase(
            id="playground",
            name="Execução Livre",
            test_code="pass",
            is_hidden=False,
            hint_on_fail="Verifique o código e o traceback em stderr.",
        )
    ]

    res = runner.execute(
        code,
        tests=tests,
        timeout_seconds=timeout_seconds,
        memory_limit_mb=memory_limit_mb,
        extra_ro_files=extra_ro_files or None,
    )

    clean_stdout, charts = extract_charts_from_stdout(res.stdout)
    stderr_text = res.stderr or ""
    if res.error_message and res.error_message not in stderr_text:
        stderr_text = (
            f"{stderr_text}\n{res.error_message}".strip()
            if stderr_text
            else res.error_message
        )
    stderr_text = _truncate_utf8(stderr_text, MAX_OUTPUT_BYTES)

    ok = bool(res.load_ok and not res.timed_out and res.error_type is None)
    return {
        "ok": ok,
        "stdout": clean_stdout,
        "stderr": stderr_text,
        "error_type": res.error_type,
        "execution_time_ms": float(res.execution_time_ms),
        "timed_out": bool(res.timed_out),
        "sandbox_engine": res.sandbox_engine,
        "mounted_files": sorted(extra_ro_files.keys()),
        "charts": charts,
    }
