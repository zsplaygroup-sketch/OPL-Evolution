#!/usr/bin/env python3
"""Restaura catalogacao de ZSO com SYSTEM.CNF nao padrao na v1.8.

Aplica depois de diagnostico_zso_usb_v18.py. Mantem o leitor original
primeiro e oferece fallback somente para imagens que seriam descartadas.
Nao altera o decodificador ZSO, a interface principal ou arquivos USB.
"""
from pathlib import Path

def replace_one(p, old, new, label):
    fp = Path(p)
    src = fp.read_text(encoding="utf-8")
    n = src.count(old)
    if n != 1:
        raise SystemExit(f"FALHA {label}: ancora {n} vezes (esperado 1)")
    fp.write_text(src.replace(old,new,1),encoding="utf-8")
    print("OK",label)

replace_one("src/supportbase.c",
  "#include <ps2sdkapi.h>   // lseek64",
  "#include <ps2sdkapi.h>   // lseek64\n#include <ctype.h>\n#include <strings.h>",
  "headers da recuperacao de SYSTEM.CNF")

fallback = r'''
/* SD CEARA v1.8 - recuperar jogos cujo SYSTEM.CNF nao e reconhecido
 * pelo leitor historico. Na maioria das vezes nao executa nada aqui:
 * a rotina original continua sendo a primeira tentativa.
 */
unsigned int sdZsoCnfRecovered;

static int sdBootFromRawCnf(const char *path, char *out, int maxlen)
{
    FILE *f = fopen(path, "rb");
    unsigned char raw[4096];
    char cleaned[sizeof(raw) + 1];
    size_t n, i, k, j = 0;
    int hasBoot2, keyLen;

    if (!f) return -1;
    n = fread(raw, 1, sizeof(raw), f);
    fclose(f);
    if (!n) return -1;

    /* Alguns patches usam BOM, NUL, espacos e maiusculas variaveis. */
    for (i = 0; i < n; i++)
        if (raw[i] != '\0')
            cleaned[j++] = (char)raw[i];
    cleaned[j] = '\0';

    for (hasBoot2 = 1; hasBoot2 >= 0; hasBoot2--) {
        const char *key = hasBoot2 ? "BOOT2" : "BOOT";
        keyLen = hasBoot2 ? 5 : 4;
        for (i = 0; i + keyLen < j; i++) {
            size_t begin, end, pathStart, pathLen;
            if (i > 0 && (isalnum((unsigned char)cleaned[i-1]) ||
                          cleaned[i-1] == '_')) continue;
            if (strncasecmp(cleaned+i, key, keyLen) != 0) continue;
            k = i + keyLen;
            if (isalnum((unsigned char)cleaned[k]) || cleaned[k] == '_')
                continue;
            while (k < j && isspace((unsigned char)cleaned[k])) k++;
            if (k >= j || cleaned[k] != '=') continue;
            k++;
            while (k < j && isspace((unsigned char)cleaned[k])) k++;
            if (k >= j) continue;
            if (cleaned[k] == '"' || cleaned[k] == '\'') k++;
            begin = k;
            while (k < j && cleaned[k] != ';' && cleaned[k] != '"' &&
                   cleaned[k] != '\'' &&
                   !isspace((unsigned char)cleaned[k])) k++;
            end = k;
            pathStart = begin;
            for (k = begin; k < end; k++)
                if (cleaned[k] == ':' || cleaned[k] == '\\' ||
                    cleaned[k] == '/')
                    pathStart = k + 1;
            pathLen = end - pathStart;
            if (pathLen > 0 && pathLen <= (size_t)maxlen) {
                memcpy(out, cleaned + pathStart, pathLen);
                out[pathLen] = '\0';
                LOG("SD CEARA: SYSTEM.CNF alternativo recuperou BOOT: %s\n", out);
                return 0;
            }
        }
    }
    return -1;
}

static int sdBootFromRoot(const char *root, char *out, int maxlen)
{
    DIR *dir = opendir(root);
    struct dirent *entry;
    char candidate[GAME_STARTUP_MAX] = "";
    int matches = 0;

    if (!dir) return -1;
    while ((entry = readdir(dir)) != NULL) {
        const char *name = entry->d_name;
        size_t n = strlen(name);
        /* Busca um identificador REAL de executavel, nunca fabrica serial. */
        if (n >= 11 &&
            isalpha((unsigned char)name[0]) &&
            isalpha((unsigned char)name[1]) &&
            isalpha((unsigned char)name[2]) &&
            isalpha((unsigned char)name[3]) &&
            name[4] == '_' &&
            isdigit((unsigned char)name[5]) &&
            isdigit((unsigned char)name[6]) &&
            isdigit((unsigned char)name[7]) &&
            name[8] == '.' &&
            isdigit((unsigned char)name[9]) &&
            isdigit((unsigned char)name[10]) &&
            (name[11] == '\0' || name[11] == ';')) {
            if (maxlen < 11) continue;
            memcpy(candidate, name, 11);
            candidate[11] = '\0';
            matches++;
        }
    }
    closedir(dir);
    if (matches != 1) return -1;
    memcpy(out, candidate, 12);
    LOG("SD CEARA: unico executavel serial encontrado: %s\n", out);
    return 0;
}

static int sdGetStartupExecName(const char *path, char *out, int maxlen)
{
    static const char *const systemCnfPaths[] = {
        "iso:/SYSTEM.CNF;1", "iso:/SYSTEM.CNF",
        "iso:/system.cnf;1", "iso:/system.cnf"
    };
    size_t i;
    int original = GetStartupExecName(path, out, maxlen);
    if (original == 0) return 0;

    /* Primeiro tentar as variantes de nome com o leitor historico. */
    for (i = 0; i < sizeof(systemCnfPaths)/sizeof(systemCnfPaths[0]); i++) {
        if (strcmp(path, systemCnfPaths[i]) != 0 &&
            GetStartupExecName(systemCnfPaths[i], out, maxlen) == 0) {
            sdZsoCnfRecovered++;
            return 0;
        }
    }
    /* Depois, parser tolerante para BOOT2/BOOT de patches. */
    for (i = 0; i < sizeof(systemCnfPaths)/sizeof(systemCnfPaths[0]); i++) {
        if (sdBootFromRawCnf(systemCnfPaths[i], out, maxlen) == 0) {
            sdZsoCnfRecovered++;
            return 0;
        }
    }
    /* Por ultimo, serial de UM UNICO executavel existente na imagem. */
    if (sdBootFromRoot("iso:/", out, maxlen) == 0) {
        sdZsoCnfRecovered++;
        return 0;
    }
    return original;
}
'''
replace_one("src/supportbase.c",
    "static void freeISOGameListCache(struct game_cache_list *cache);",
    fallback+"\nstatic void freeISOGameListCache(struct game_cache_list *cache);",
    "fallback unico sem alterar o leitor padrao")

replace_one("src/supportbase.c",
    'MountFD < 0 || GetStartupExecName("iso:/SYSTEM.CNF;1", startup, GAME_STARTUP_MAX - 1) != 0',
    'MountFD < 0 || sdGetStartupExecName("iso:/SYSTEM.CNF;1", startup, GAME_STARTUP_MAX - 1) != 0',
    "usar recuperacao somente para imagens rejeitadas")

replace_one("src/supportbase.c",
    "    sdZsoSeen = sdZsoListed = sdZsoCache = 0;",
    "    sdZsoSeen = sdZsoListed = sdZsoCache = 0;\n    sdZsoCnfRecovered = 0;",
    "limpar contador de recuperacao")

replace_one("src/supportbase.c",
    "if (sdIsBomba && sdBombaStatus != 4) sdBombaStatus = 7;",
    "if (sdIsBomba && sdBombaStatus != 4) sdBombaStatus = 7;",
    "garantir compatibilidade com diagnostico anterior")
# Contador no SELECT para comprovar que a rotina alternativa foi chamada.
replace_one("src/evo_ui.c",
    "        extern unsigned int sdZsoSeen, sdZsoListed, sdZsoCache;",
    "        extern unsigned int sdZsoSeen, sdZsoListed, sdZsoCache, sdZsoCnfRecovered;",
    "expor recuperacoes no diagnostico")
replace_one("src/evo_ui.c",
    'snprintf(text, sizeof(text), "ZSO vistos:%u  listados:%u  cache:%u",\n                 sdZsoSeen, sdZsoListed, sdZsoCache);',
    'snprintf(text, sizeof(text), "ZSO:%u  lista:%u  cache:%u  recuperados:%u",\n                 sdZsoSeen, sdZsoListed, sdZsoCache, sdZsoCnfRecovered);',
    "relatar quantidade de jogos recuperados")
print("PATCH COMPLETO: fallback restrito aos jogos nao identificados")
