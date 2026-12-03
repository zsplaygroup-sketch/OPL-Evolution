#!/usr/bin/env python3
"""SD Ceara v1.8: Rede SMB editavel no renderer XMB REAL, sem tocar em backend/IOP."""
from pathlib import Path
import re

path = Path("src/evo_ui.c")
src = path.read_text(encoding="utf-8")
start = r"static void evoXmbTechNetwork\(void\)\n\{"
pattern = start + r"[\s\S]*?\n\}"

replacement = r'''static void evoXmbTechNetwork(void)
{
    char value[92];
    char line[112];
    int row;
    int first;

    /* This is the REAL XMB renderer selected by evoXmbDrawTechnical.
     * The legacy evoDrawNetwork is not used in the v1.8 custom frontend. */
    evoXmbTechTitle("REDE SMB - EDITAVEL V2");

    first = evoNetworkSelection > 6 ? evoNetworkSelection - 6 : 0;
    for (row = first; row < EVO_NET_ROW_COUNT && row < first + 7; ++row) {
        evoNetworkGetValue(row, value, sizeof(value));
        evoXmbTechRow(157 + (row - first) * 25,
                       evoNetworkLabels[row],
                       value,
                       evoFocus == EVO_FOCUS_CONTENT && row == evoNetworkSelection);
    }

    snprintf(line, sizeof(line), "%d/%d  |  %s",
             evoNetworkSelection + 1, EVO_NET_ROW_COUNT,
             evoNetworkNotice[0] ? evoNetworkNotice : "X: editar  |  Salvar configuracao");
    evoXmbMini(38, 343, 362, line, evoNetworkNotice[0] ? evoColCyan : evoColMuted);

    evoXmbTechHelp(0);
    evoXmbMini(440, 216, 160, "REDE EDITAVEL V2", evoColCyan);
    evoXmbMini(440, 244, 160, "X: editar o campo", evoColWhite);
    evoXmbMini(440, 267, 160, "Cima/baixo: navegar", evoColWhite);
    evoXmbMini(440, 346, 160, "SMB: configuravel", evoColWhite);
}'''
patched, count = re.subn(pattern, lambda _: replacement, src, count=1)
if count != 1:
    print("DIAGNOSTICO: simbolos de rede no fonte final:")
    for m in re.finditer(r"evoXmbTechNetwork|evoXmbDrawTechnical|evoXmbTech|Informacoes somente|Network status", src):
        print("RENDERER:", repr(src[max(0, m.start()-180):m.start()+310]))
    raise SystemExit(f"FALHA: renderer XMB ativo nao encontrado exatamente uma vez (achados {count})")

# Fail closed: don't produce a green build when only the unused legacy renderer changed.
if "case EVO_NETWORK: evoXmbTechNetwork(); break;" not in patched:
    raise SystemExit("FALHA: evoXmbTechNetwork nao esta ligado ao renderer XMB")
if "evoXmbDrawTechnical();" not in patched:
    raise SystemExit("FALHA: painel tecnico XMB nao esta ligado ao programa")
for token in [
    "static void evoNetworkInput(void)",
    "evoNetworkBegin();",
    "saveConfig(CONFIG_OPL | CONFIG_NETWORK, 0)",
    "static void evoNetworkGetValue(int row",
    "REDE EDITAVEL V2",
]:
    if token not in patched:
        raise SystemExit("FALHA: componente esperado nao encontrado: " + token)
if "Informacoes somente para consulta." in replacement:
    raise SystemExit("FALHA: tela ainda e somente leitura")

path.write_text(patched, encoding="utf-8")
print("OK: evoXmbTechNetwork substituida no renderer realmente usado pela v1.8")
print("OK: editor nativo, selecao, gravacao e marcador REDE EDITAVEL V2 integrados")
