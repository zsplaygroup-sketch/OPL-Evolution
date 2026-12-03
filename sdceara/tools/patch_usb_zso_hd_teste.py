from pathlib import Path

def patch_one(path, old, new, desc):
    p = Path(path)
    src = p.read_text(encoding="utf-8")
    count = src.count(old)
    if count != 1:
        raise SystemExit(f"ABORTADO: {desc}: esperado 1 trecho, encontrados {count}")
    p.write_text(src.replace(old, new, 1), encoding="utf-8")
    print("OK:", desc)

# Leitura ZSO: controladoras USB de HD podem devolver leituras parciais.
# Tentar completar o bloco, com espera limitada; nunca modificar a leitura ISO comum.
patch_one("modules/isofs/isofs.c",
          "#include <thsemap.h>",
          "#include <thsemap.h>\n#include <thbase.h>",
          "incluir DelayThread IOP")
patch_one("modules/isofs/imports.lst",
          "thsemap_IMPORTS_end\n\n",
          "thsemap_IMPORTS_end\n\nthbase_IMPORTS_start\nI_DelayThread\nthbase_IMPORTS_end\n\n",
          "import de DelayThread no modulo ISOFS")
patch_one("modules/isofs/irx_imports.h",
          "#include <thsemap.h>",
          "#include <thsemap.h>\n#include <thbase.h>",
          "incluir macros de import thbase na tabela ISOFS")
anchor = """int read_raw_data(u8 *addr, u32 size, u32 offset, u32 shift)
{
    u32 lba = offset / (2048 >> shift);  // avoid overflow by shifting sector size instead of offset
    u32 pos = (offset << shift) & 2047;  // doesn't matter if it overflows since we only care about the 11 LSB anyways
    longLseek(MountPoint.fd, lba);       // seek to sector
    lseek(MountPoint.fd, pos, SEEK_CUR); // seek within sector
    return read(MountPoint.fd, addr, size);
}"""
replacement = """/* SD CEARA - TESTE ZSO/HD: completar leituras curtas do bloco USB.
 * Sem gravacoes e sem alterar o caminho de leitura ISO convencional.
 */
static int isofsReadFull(int fd, u8 *buffer, u32 size)
{
    u32 copied = 0;
    unsigned int retries = 0;
    while (copied < size) {
        int n = read(fd, buffer + copied, size - copied);
        if (n > 0) {
            copied += n;
            retries = 0;
            continue;
        }
        if (++retries > 4)
            return n < 0 ? n : -EIO;
        DelayThread(15000);
    }
    return copied;
}

int read_raw_data(u8 *addr, u32 size, u32 offset, u32 shift)
{
    u32 lba = offset / (2048 >> shift);
    u32 pos = (offset << shift) & 2047;
    longLseek(MountPoint.fd, lba);
    if (lseek(MountPoint.fd, pos, SEEK_CUR) < 0)
        return -EIO;
    return isofsReadFull(MountPoint.fd, addr, size);
}"""
patch_one("modules/isofs/isofs.c", anchor, replacement, "leitura ZSO completa")
patch_one("modules/isofs/isofs.c",
          "read(fd, &ziso_data, sizeof(ziso_data)) == sizeof(ziso_data)",
          "isofsReadFull(fd, (u8 *)&ziso_data, sizeof(ziso_data)) == sizeof(ziso_data)",
          "cabecalho ZSO com leitura completa")

patch_one("modules/isofs/zso.c",
          """    u32 cur_block = lsn;

    if (lsn >= ziso_total_block) {""",
          """    u32 cur_block = lsn;

    if (ziso_idx_cache == NULL || ziso_tmp_buf == NULL)
        return 0;
    if (lsn >= ziso_total_block) {""",
          "validar buffer do leitor ZSO")
patch_one("modules/isofs/zso.c",
          """        read_raw_data((u8 *)ziso_idx_cache, ZISO_IDX_MAX_ENTRIES * sizeof(u32), lsn * 4 + sizeof(ZISO_header), 0);
        ziso_idx_start_block = lsn;""",
          """        const u32 bytes = ZISO_IDX_MAX_ENTRIES * sizeof(u32);
        if (read_raw_data((u8 *)ziso_idx_cache, bytes, lsn * 4 + sizeof(ZISO_header), 0) != bytes)
            return 0;
        ziso_idx_start_block = lsn;""",
          "validar leitura do indice ZSO")
patch_one("modules/isofs/zso.c",
          """    u8 *c_buff = addr + (count * 2048) - compressed_size;
    read_raw_data(c_buff, compressed_size, o_start, ziso_align);""",
          """    if (compressed_size > count * 2048)
        return 0;
    u8 *c_buff = addr + (count * 2048) - compressed_size;
    if (read_raw_data(c_buff, compressed_size, o_start, ziso_align) != compressed_size)
        return 0;""",
          "validar bloco comprimido")

# Diagnostico EE: mostrar qual etapa descarta ZSO sem gravar no HD.
patch_one("src/supportbase.c",
          "/// internal linked list used to populate the list from directory listing",
          """/* Contadores apenas para TESTE ZSO/HD; nao interferem na logica de jogos. */
unsigned int sdZsoCandidates = 0;
unsigned int sdZsoListed = 0;
unsigned int sdZsoMountFailures = 0;
unsigned int sdZsoCnfFailures = 0;

/// internal linked list used to populate the list from directory listing""",
          "contadores de diagnostico EE")
patch_one("src/supportbase.c",
          """            if (format <= 0 || NameLen > ISO_GAME_NAME_MAX)
                continue; // Skip files that cannot be supported properly.

            strcpy(fullpath + base_path_len + 1, dirent->d_name);""",
          """            if (format <= 0 || NameLen > ISO_GAME_NAME_MAX)
                continue; // Skip files that cannot be supported properly.

            const size_t sdNameLen = strlen(dirent->d_name);
            const int sdIsZso = sdNameLen >= 4 &&
                strcasecmp(dirent->d_name + sdNameLen - 4, ".zso") == 0;
            if (sdIsZso)
                sdZsoCandidates++;

            strcpy(fullpath + base_path_len + 1, dirent->d_name);""",
          "contar arquivos ZSO validos")
patch_one("src/supportbase.c",
          """                if (MountFD < 0 || GetStartupExecName("iso:/SYSTEM.CNF;1", startup, GAME_STARTUP_MAX - 1) != 0) {
                    fileXioUmount("iso:");
                    *glist = next->next;""",
          """                if (MountFD < 0 || GetStartupExecName("iso:/SYSTEM.CNF;1", startup, GAME_STARTUP_MAX - 1) != 0) {
                    if (sdIsZso) {
                        if (MountFD < 0) sdZsoMountFailures++;
                        else sdZsoCnfFailures++;
                    }
                    if (MountFD >= 0)
                        fileXioUmount("iso:");
                    *glist = next->next;""",
          "classificar falha ao montar ZSO")
patch_one("src/supportbase.c",
          """            game->sizeMB = 0;

            count++;
        }
        closedir(dir);""",
          """            game->sizeMB = 0;

            if (sdIsZso)
                sdZsoListed++;
            count++;
        }
        closedir(dir);""",
          "contar ZSO listado")

patch_one("src/evo_ui.c",
          """    evoXmbMini(440, 291, 170, gEnableILK ? "iLink: ligado" : "iLink: desligado", evoColWhite);

    /* Cover the dashboard tiles baked into the image on this read-only screen. */""",
          """    evoXmbMini(440, 291, 170, gEnableILK ? "iLink: ligado" : "iLink: desligado", evoColWhite);

    /* Diagnostico ZSO: quantos arquivos foram vistos/descartados no leitor. */
    {
        extern unsigned int sdZsoCandidates;
        extern unsigned int sdZsoListed;
        extern unsigned int sdZsoMountFailures;
        extern unsigned int sdZsoCnfFailures;
        snprintf(text, sizeof(text), "ZSO visto:%u ok:%u",
                 sdZsoCandidates, sdZsoListed);
        evoXmbMini(440, 313, 170, text, evoColWhite);
        snprintf(text, sizeof(text), "Falha mount:%u cnf:%u",
                 sdZsoMountFailures, sdZsoCnfFailures);
        evoXmbMini(440, 337, 170, text, evoColWhite);
    }

    /* Cover the dashboard tiles baked into the image on this read-only screen. */""",
          "diagnostico na tela SELECT")
print("PATCH ZSO/HD pronto: somente isofs, zso, scanner e tela diagnostico")
