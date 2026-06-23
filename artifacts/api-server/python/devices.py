"""Static registry of edge and GPU devices with memory specs."""

DEVICES = [
    # ── Phones ──────────────────────────────────────────────
    {"id": "phone_4gb", "name": "Phone / 4 GB RAM", "category": "phone", "memory_gb": 4.0,
     "description": "Budget Android (Samsung A-series, etc.)", "notes": "OS takes ~1.5 GB; usable ≈2.5 GB"},
    {"id": "phone_6gb", "name": "Phone / 6 GB RAM", "category": "phone", "memory_gb": 6.0,
     "description": "Mid-range Android", "notes": "Usable ≈4 GB"},
    {"id": "phone_8gb", "name": "Phone / 8 GB RAM", "category": "phone", "memory_gb": 8.0,
     "description": "iPhone 15 Pro / high-end Android", "notes": "Usable ≈5-6 GB"},
    {"id": "phone_12gb", "name": "Phone / 12 GB RAM", "category": "phone", "memory_gb": 12.0,
     "description": "iPhone 16 Pro Max / Pixel 9 Pro XL", "notes": "Usable ≈8 GB"},

    # ── Raspberry Pi ─────────────────────────────────────────
    {"id": "rpi5_4gb", "name": "Raspberry Pi 5 / 4 GB", "category": "raspberry_pi", "memory_gb": 4.0,
     "description": "Pi 5 4 GB LPDDR4X", "notes": "CPU inference only; shared with OS"},
    {"id": "rpi5_8gb", "name": "Raspberry Pi 5 / 8 GB", "category": "raspberry_pi", "memory_gb": 8.0,
     "description": "Pi 5 8 GB LPDDR4X – recommended for LLMs", "notes": "CPU inference only"},
    {"id": "rpi4_4gb", "name": "Raspberry Pi 4 / 4 GB", "category": "raspberry_pi", "memory_gb": 4.0,
     "description": "Pi 4 Model B 4 GB", "notes": "Slower DDR4; CPU only"},
    {"id": "rpi4_8gb", "name": "Raspberry Pi 4 / 8 GB", "category": "raspberry_pi", "memory_gb": 8.0,
     "description": "Pi 4 Model B 8 GB", "notes": "CPU only"},

    # ── NVIDIA Jetson ─────────────────────────────────────────
    {"id": "jetson_orin_nano_4gb", "name": "Jetson Orin Nano 4 GB", "category": "jetson", "memory_gb": 4.0,
     "description": "Entry Orin; unified CPU+GPU memory", "notes": "GPU-accelerated inference; 40 TOPS"},
    {"id": "jetson_orin_nano_8gb", "name": "Jetson Orin Nano 8 GB", "category": "jetson", "memory_gb": 8.0,
     "description": "Orin Nano 8 GB dev kit", "notes": "40 TOPS; good for 1-3B models"},
    {"id": "jetson_orin_nx_8gb", "name": "Jetson Orin NX 8 GB", "category": "jetson", "memory_gb": 8.0,
     "description": "Orin NX 8 GB", "notes": "100 TOPS; suits 3-7B models"},
    {"id": "jetson_orin_nx_16gb", "name": "Jetson Orin NX 16 GB", "category": "jetson", "memory_gb": 16.0,
     "description": "Orin NX 16 GB", "notes": "100 TOPS; good for 7-13B models"},
    {"id": "jetson_agx_orin_32gb", "name": "Jetson AGX Orin 32 GB", "category": "jetson", "memory_gb": 32.0,
     "description": "AGX Orin 32 GB", "notes": "275 TOPS; can run 13-30B models"},
    {"id": "jetson_agx_orin_64gb", "name": "Jetson AGX Orin 64 GB", "category": "jetson", "memory_gb": 64.0,
     "description": "AGX Orin 64 GB", "notes": "275 TOPS; highest-memory Jetson"},

    # ── Laptop GPUs ───────────────────────────────────────────
    {"id": "laptop_rtx4060_8gb", "name": "RTX 4060 Laptop 8 GB", "category": "laptop_gpu", "memory_gb": 8.0,
     "description": "NVIDIA RTX 4060 Laptop GPU", "notes": None},
    {"id": "laptop_rtx4070_8gb", "name": "RTX 4070 Laptop 8 GB", "category": "laptop_gpu", "memory_gb": 8.0,
     "description": "NVIDIA RTX 4070 Laptop GPU", "notes": None},
    {"id": "apple_m1_8gb", "name": "Apple M1 / 8 GB", "category": "laptop_gpu", "memory_gb": 8.0,
     "description": "Apple M1 unified memory (8 GB)", "notes": "Shared CPU/GPU; ~75% available to model ≈6 GB"},
    {"id": "apple_m1_16gb", "name": "Apple M1 / 16 GB", "category": "laptop_gpu", "memory_gb": 16.0,
     "description": "Apple M1 unified memory (16 GB)", "notes": "Excellent for 7-13B models with MLX"},
    {"id": "apple_m2_16gb", "name": "Apple M2 / 16 GB", "category": "laptop_gpu", "memory_gb": 16.0,
     "description": "Apple M2 unified memory (16 GB)", "notes": None},
    {"id": "apple_m2_24gb", "name": "Apple M2 Pro / 24 GB", "category": "laptop_gpu", "memory_gb": 24.0,
     "description": "Apple M2 Pro unified memory (24 GB)", "notes": None},
    {"id": "apple_m3_max_128gb", "name": "Apple M3 Max / 128 GB", "category": "laptop_gpu", "memory_gb": 128.0,
     "description": "Apple M3 Max max config", "notes": "Can run very large models on-device"},

    # ── Desktop / Workstation GPUs ────────────────────────────
    {"id": "rtx3080_10gb", "name": "RTX 3080 10 GB", "category": "desktop_gpu", "memory_gb": 10.0,
     "description": "NVIDIA RTX 3080", "notes": None},
    {"id": "rtx3090_24gb", "name": "RTX 3090 24 GB", "category": "desktop_gpu", "memory_gb": 24.0,
     "description": "NVIDIA RTX 3090", "notes": None},
    {"id": "rtx4070_12gb", "name": "RTX 4070 12 GB", "category": "desktop_gpu", "memory_gb": 12.0,
     "description": "NVIDIA RTX 4070", "notes": None},
    {"id": "rtx4080_16gb", "name": "RTX 4080 16 GB", "category": "desktop_gpu", "memory_gb": 16.0,
     "description": "NVIDIA RTX 4080", "notes": None},
    {"id": "rtx4090_24gb", "name": "RTX 4090 24 GB", "category": "desktop_gpu", "memory_gb": 24.0,
     "description": "NVIDIA RTX 4090", "notes": None},
    {"id": "rtx5090_32gb", "name": "RTX 5090 32 GB", "category": "desktop_gpu", "memory_gb": 32.0,
     "description": "NVIDIA RTX 5090", "notes": None},
    {"id": "a100_40gb", "name": "A100 40 GB", "category": "workstation_gpu", "memory_gb": 40.0,
     "description": "NVIDIA A100 SXM/PCIe 40 GB", "notes": None},
    {"id": "a100_80gb", "name": "A100 80 GB", "category": "workstation_gpu", "memory_gb": 80.0,
     "description": "NVIDIA A100 80 GB", "notes": None},
]

DEVICE_MAP = {d["id"]: d for d in DEVICES}
