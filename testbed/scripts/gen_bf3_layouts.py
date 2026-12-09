#!/usr/bin/env python3
"""Build bf3_layouts.json: every BF3 register read used by bf3_regs.py, with
its register ID, size, the request bytes (index fields only, all else 0) and
the field table to decode the reply.

Source: NVIDIA's register database in the open-source mstflint repository,
tools_layouts/adb/prm/hca/ext/register_access_table.adb
(git clone --depth 1 https://github.com/Mellanox/mstflint).

Bit convention (checked against mstreg --show_reg on the BF3): a field at
offset "0xB.b" with size s is (big-endian dword at byte B >> b) & (2**s - 1).
Sizes "0xN.0" are N bytes. Unions are resolved by the read's selector.

Usage: gen_bf3_layouts.py <register_access_table.adb> > bf3_layouts.json
"""
import json, re, sys

src = open(sys.argv[1]).read()
nodes = {m.group(1): m.group(0) for m in re.finditer(r'<node name="([^"]+)".*?</node>', src, re.S)}
FIELD = re.compile(r'<field name="([^"]+)"\s+offset="0x([0-9a-f]+)\.(\d+)"\s+size="0x([0-9a-f]+)\.(\d+)"(.*?)/>', re.S)


def fields(node, base=0, pick=None, prefix=""):
    """Flatten a node into [name, byte, bit, size_bits, enum|None]; pick chooses union members."""
    out = []
    for m in FIELD.finditer(nodes[node]):
        name, byte, bit, sb, sbit, rest = m.groups()
        byte, bit, size = int(byte, 16) + base, int(bit), int(sb, 16) * 8 + int(sbit)
        if name.startswith("reserved"):
            continue
        sub = re.search(r'subnode="([^"]+)"', rest)
        if sub:
            sn = sub.group(1)
            if "attr_is_union" in nodes[sn].split(">")[0]:
                want = (pick or {}).get(sn)
                for um in FIELD.finditer(nodes[sn]):
                    if want and re.search(r'subnode="%s"' % want, um.group(6)):
                        out += fields(want, byte, pick, prefix)
            else:
                out += fields(sn, byte, pick, prefix + (name + "." if name != sn else ""))
            continue
        if size > 32:
            continue
        e = re.search(r'enum="([^"]*)"', rest)
        en = {str(int(v, 16)): k for k, v in (x.split("=") for x in e.group(1).split(","))} if e else None
        out.append([prefix + name, byte, bit, size, en])
    return out


def index_bytes(node, size, idx):
    """Request buffer: only the named INDEX fields set; everything else 0."""
    buf = bytearray(size)
    known = {}
    for m in FIELD.finditer(nodes[node]):
        name, byte, bit, sb, sbit, rest = m.groups()
        known[name] = (int(byte, 16), int(bit), int(sb, 16) * 8 + int(sbit), 'access="INDEX"' in rest)
    for k, v in idx.items():
        byte, bit, size_b, is_index = known[k]
        assert is_index or k in ("grp", "proto_mask"), f"{node}.{k} is not an INDEX field"
        w = int.from_bytes(buf[byte:byte + 4], "big") | ((v & ((1 << size_b) - 1)) << bit)
        buf[byte:byte + 4] = w.to_bytes(4, "big")
    return buf.hex()


def size_of(node):
    m = re.search(r'size="0x([0-9a-f]+)\.(\d+)"', nodes[node].split(">")[0])
    return int(m.group(1), 16)


PORT = {"local_port": 1}
READS = {}
# PDDR: port diagnostics, one read per page
PDDR_PAGES = {0: "pddr_operation_info_page_ext", 1: "pddr_troubleshooting_page_ext", 2: "pddr_phy_info_page_ext",
              3: "pddr_module_info_ext", 6: "pddr_link_down_info_page_ext", 8: "pddr_link_up_info_page_ext",
              0xb: "pddr_link_partner_info_ext", 0xf: "pddr_link_health_page_ext"}
for pg, sub in PDDR_PAGES.items():
    READS[f"PDDR{pg:x}"] = dict(reg="pddr_reg_ext", reg_id=0x5031, idx={**PORT, "page_select": pg},
                                pick={"pddr_reg_page_data_auto_ext": sub,
                                      # page 1: the firmware's own status code (group_opcode 0 = monitor opcodes)
                                      "pddr_troubleshooting_page_status_opcode_auto_ext": "pddr_monitor_opcode_ext"})
# PPCNT: every Ethernet / physical-layer counter group (GET with clr = 0: reading never clears)
grp_enum = re.search(r'<field name="grp".*?enum="([^"]*)"', nodes["ppcnt_reg_ext"], re.S).group(1)
GRP = {k: int(v, 16) for k, v in (x.split("=") for x in grp_enum.split(","))}
SUB = {m.group(2): m.group(1) for m in re.finditer(r'subnode="([^"]+)"\s+selected_by="([^"]+)"',
                                                   nodes["ppcnt_reg_counter_set_auto_ext"])}
for g in ("IEEE_802_3_Counters", "RFC_2863_Counters", "RFC_2819_Counters", "RFC_3635_Counters",
          "Ethernet_Extended_Counters", "Ethernet_Discard_Counters", "Per_Priority_Counters",
          "Per_Traffic_Class_Counters", "Per_Traffic_Class_Congestion_Counters", "Physical_Layer_Counters",
          "Physical_Layer_Statistical_Counters", "PLR_counters_group", "RS_FEC_Histogram_group",
          "physical_layer_recovery_counters"):
    if g in GRP and g in SUB:
        READS[f"PPCNT_{g}"] = dict(reg="ppcnt_reg_ext", reg_id=0x5008, idx={**PORT, "grp": GRP[g]},
                                   pick={"ppcnt_reg_counter_set_auto_ext": SUB[g]})
READS["PTYS"] = dict(reg="ptys_reg_ext", reg_id=0x5004, idx={**PORT, "proto_mask": 4}, pick={})
READS["PAOS"] = dict(reg="paos_reg_ext", reg_id=0x5006, idx=PORT, pick={})
READS["PPLM"] = dict(reg="pplm_reg_ext", reg_id=0x5023, idx=PORT, pick={})
READS["PMLP"] = dict(reg="pmlp_reg_ext", reg_id=0x5002, idx=PORT, pick={})
for lane in range(4):
    READS[f"SLRG{lane}"] = dict(reg="slrg_reg_ext", reg_id=0x5028, idx={**PORT, "lane": lane}, pick={})
    READS[f"SLTP{lane}"] = dict(reg="sltp_reg_ext", reg_id=0x5027, idx={**PORT, "lane": lane}, pick={})

# SLRG / SLTP: the page layout depends on the SerDes generation, which the card
# reports in the reply's "version" field (byte 0, bits 27:24). Store one field
# table per version; the decoder picks the one matching the reply.
VARIANTS = {"slrg_reg_ext": ("slrg_reg_page_data_auto_ext",
                             {0: "slrg_40nm_28nm_ext", 1: "slrg_40nm_28nm_ext", 3: "slrg_16nm_ext", 4: "slrg_7nm_ext",
                              5: "slrg_5nm_ext", 6: "slrg_serdes_gen_8_ext", 7: "slrg_3nm_serdes_gen_7p5_ext"}),
            "sltp_reg_ext": ("sltp_reg_page_data_auto_ext",
                             {0: "sltp_28nm_40nm_ext", 1: "sltp_28nm_40nm_ext", 3: "sltp_16nm_ext", 4: "sltp_7nm_ext",
                              5: "sltp_5nm_ext", 6: "sltp_serdes_gen_8_ext", 7: "prod_3nm_serdes_gen_7p5_ext"})}

out = {"source": "mstflint tools_layouts/adb/prm/hca/ext/register_access_table.adb", "reads": {}}
for name, r in READS.items():
    if r["reg"] not in nodes:
        continue
    size = size_of(r["reg"])
    out["reads"][name] = {"reg_id": r["reg_id"], "size": size,
                          "request": index_bytes(r["reg"], size, r["idx"]),
                          "fields": fields(r["reg"], 0, r["pick"])}
    if name == "PDDR1":   # ASCII status message: page byte 0xc, 0xec bytes; page data starts at register byte 8
        out["reads"][name]["strings"] = [["status_message", 8 + 0xc, 0xec]]
        # mstreg 4.21 on max-dev-4 lists "advanced_opcode" between monitor_opcode and status_message;
        # the public database lacks it. Assumed to be the dword at page offset 0x8.
        out["reads"][name]["fields"].append(["advanced_opcode_assumed", 8 + 0x8, 0, 32, None])
    if r["reg"] in VARIANTS:
        un, by_ver = VARIANTS[r["reg"]]
        out["reads"][name]["version_field"] = [0, 24, 4]
        out["reads"][name]["variants"] = {str(v): fields(r["reg"], 0, {un: sub}) for v, sub in by_ver.items()
                                          if sub in nodes}
json.dump(out, sys.stdout, indent=0)
