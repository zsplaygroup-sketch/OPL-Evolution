#!/usr/bin/env python3
"""Diagnostico NAO-INVASIVO para jogos ZSO que desaparecem na v1.8.
Executar DEPOIS das correcoes normais do workflow e do render SELECT.
Nao modifica ISOFS, ZSO, estruturas base_game_info_t nem arquivo games.bin.
"""
from pathlib import Path

def exact(path, before, after, why):
    p=Path(path)
    raw=p.read_text(encoding="utf-8")
    count=raw.count(before)
    if count != 1:
        raise SystemExit("ABORTADO %s: esperado 1, encontrado %d" % (why,count))
    p.write_text(raw.replace(before,after,1),encoding="utf-8")
    print("OK:",why)

fields="""/* SD CEARA: contadores de diagnostico ZSO, nao interferem no carregador */
unsigned int sdZsoSeen;
unsigned int sdZsoListed;
unsigned int sdZsoCache;
unsigned int sdZsoInvalidName;
unsigned int sdZsoMountFail;
unsigned int sdZsoBootFail;
/* Bomba: 0=nao encontrado, 1=visto, 2=nome, 4=cache,
 * 5=montagem, 6=SYSTEM.CNF, 7=incluido na lista */
unsigned int sdBombaStatus;
static int sdNameContainsBomba(const char *s)
{
    for (; *s; s++)
        if (strncasecmp(s, "bomba", 5) == 0)
            return 1;
    return 0;
}
"""
exact("src/supportbase.c",
      "/// internal linked list used to populate the list from directory listing",
      fields+"\n/// internal linked list used to populate the list from directory listing",
      "registrar contadores de enumeracao")

exact("src/supportbase.c",
      """            int NameLen;
            int format = isValidIsoName(dirent->d_name, &NameLen);

            if (format <= 0 || NameLen > ISO_GAME_NAME_MAX)
                continue; // Skip files that cannot be supported properly.

            strcpy(fullpath + base_path_len + 1, dirent->d_name);""",
      """            int NameLen;
            const size_t sdLen = strlen(dirent->d_name);
            const int sdIsZso = sdLen >= 4 &&
                strcasecmp(dirent->d_name + sdLen - 4, ".zso") == 0;
            const int sdIsBomba = sdNameContainsBomba(dirent->d_name);
            if (sdIsZso) sdZsoSeen++;
            if (sdIsBomba) sdBombaStatus = 1;

            int format = isValidIsoName(dirent->d_name, &NameLen);
            if (format <= 0 || NameLen > ISO_GAME_NAME_MAX) {
                if (sdIsZso) sdZsoInvalidName++;
                if (sdIsBomba) sdBombaStatus = 2;
                continue; // same existing validation, no behavior change
            }

            strcpy(fullpath + base_path_len + 1, dirent->d_name);""",
      "contar arquivos enumerados antes do filtro de nomes")
exact("src/supportbase.c",
      """                // use cached entry
                memcpy(game, &cachedGInfo, sizeof(base_game_info_t));""",
      """                // use cached entry
                memcpy(game, &cachedGInfo, sizeof(base_game_info_t));
                if (sdIsZso) sdZsoCache++;
                if (sdIsBomba) sdBombaStatus = 4;""",
      "registrar entradas carregadas do cache games.bin")
exact("src/supportbase.c",
      """                if (MountFD < 0 || GetStartupExecName("iso:/SYSTEM.CNF;1", startup, GAME_STARTUP_MAX - 1) != 0) {
                    fileXioUmount("iso:");
                    *glist = next->next;""",
      """                if (MountFD < 0 || GetStartupExecName("iso:/SYSTEM.CNF;1", startup, GAME_STARTUP_MAX - 1) != 0) {
                    if (sdIsZso) {
                        if (MountFD < 0) sdZsoMountFail++;
                        else sdZsoBootFail++;
                    }
                    if (sdIsBomba) sdBombaStatus = MountFD < 0 ? 5 : 6;
                    if (MountFD >= 0) fileXioUmount("iso:");
                    *glist = next->next;""",
      "identificar rejeicao da montagem ou BOOT2")
exact("src/supportbase.c",
      """            game->format = format;
            game->sizeMB = 0;

            count++;""",
      """            game->format = format;
            game->sizeMB = 0;

            if (sdIsZso) sdZsoListed++;
            if (sdIsBomba && sdBombaStatus != 4) sdBombaStatus = 7;
            count++;""",
      "registrar ZSO efetivamente incluido na lista")
exact("src/supportbase.c",
      """    free(*list);
    *list = NULL;
    *fsize = -1;
    *gamecount = 0;""",
      """    sdZsoSeen = sdZsoListed = sdZsoCache = 0;
    sdZsoInvalidName = sdZsoMountFail = sdZsoBootFail = 0;
    sdBombaStatus = 0;
    free(*list);
    *list = NULL;
    *fsize = -1;
    *gamecount = 0;""",
      "reiniciar contadores por varredura USB")

p=Path("src/evo_ui.c")
s=p.read_text(encoding="utf-8")
mark='    evoXmbMini(38, 291, 362, gEnableArt ? "Capas: ativadas" : "Capas: desativadas", evoColWhite);'
replacement="""    /* SD CEARA v1.8: diagnostico da listagem REAL (nao interfere nos jogos) */
    {
        extern unsigned int sdZsoSeen, sdZsoListed, sdZsoCache;
        extern unsigned int sdZsoInvalidName, sdZsoMountFail, sdZsoBootFail;
        extern unsigned int sdBombaStatus;
        const char *bomba = "nao foi encontrado";
        if (sdBombaStatus == 1) bomba = "encontrado, em analise";
        else if (sdBombaStatus == 2) bomba = "nome rejeitado";
        else if (sdBombaStatus == 4) bomba = "aceito pelo cache";
        else if (sdBombaStatus == 5) bomba = "falha na montagem";
        else if (sdBombaStatus == 6) bomba = "falha no SYSTEM.CNF";
        else if (sdBombaStatus == 7) bomba = "listado com sucesso";

        snprintf(text, sizeof(text), "ZSO vistos:%u  listados:%u  cache:%u",
                 sdZsoSeen, sdZsoListed, sdZsoCache);
        evoXmbMini(38, 290, 362, text, evoColWhite);
        snprintf(text, sizeof(text), "Erros nome:%u  montar:%u  BOOT2:%u",
                 sdZsoInvalidName, sdZsoMountFail, sdZsoBootFail);
        evoXmbMini(38, 316, 362, text, evoColCyan);
        snprintf(text, sizeof(text), "Bomba Patch: %s", bomba);
        evoXmbMini(38, 341, 362, text, evoColWhite);
    }"""
assert s.count(mark)==1, "Render SELECT inesperado, validar antes de compilar"
s=s.replace(mark,replacement,1)
for old in [
    '    evoXmbMini(38, 322, 362, "PS1/ELF: sinal 240p depende", evoColMuted);',
    '    evoXmbMini(38, 339, 362, "do adaptador HDMI.", evoColMuted);',
]:
    assert s.count(old)==1, "Linha diagnostico original nao encontrada"
    s=s.replace(old,"",1)
p.write_text(s,encoding="utf-8")
print("OK: diagnostico no SELECT real do XMB, sem mudar o carregador")
