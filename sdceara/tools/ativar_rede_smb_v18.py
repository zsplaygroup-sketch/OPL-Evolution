#!/usr/bin/env python3
"""OPL Evolution v1.8: pure XMB native SMB editor, isolated from legacy modal dialogs."""
from pathlib import Path

def replace(path, before, after, label):
    p=Path(path)
    raw=p.read_text(encoding='utf-8')
    count=raw.count(before)
    if count != 1:
        raise SystemExit(f'ABORT: {label} - exact anchor count: {count}')
    p.write_text(raw.replace(before,after,1), encoding='utf-8')
    print('OK',label)

replace('include/evo_engine.h',
        'void evoEngineSync(void);',
        'void evoEngineSync(void);\nvoid evoEnginePreferNetwork(int enabled);',
        'expose explicit SMB source')

replace('src/evo_engine.c',
        'static item_list_t *evoPs2Support;',
        'static item_list_t *evoPs2Support;\nstatic int evoPreferNetwork;',
        'network source state')
replace('src/evo_engine.c',
        '''void evoEngineSync(void)
{
    item_list_t *support;
    int mode;
    int count;

    count = evoEngineSupportCount(evoPs2Support);''',
        '''void evoEnginePreferNetwork(int enabled)
{
    evoPreferNetwork = enabled ? 1 : 0;
    evoPs2Support = NULL;
    evoPs2Selection = 0;
    evoEngineResetCoverCache();
    evoEngineSync();
}

void evoEngineSync(void)
{
    item_list_t *support;
    int mode;
    int count;

    if (evoPreferNetwork) {
        support = oplGetSupport(ETH_MODE);
        if (support && support->enabled) {
            evoPs2Support = support;
            count = evoEngineSupportCount(support);
            if (evoPs2Selection >= count)
                evoPs2Selection = count > 0 ? count - 1 : 0;
        } else {
            evoPs2Support = NULL;
            evoPs2Selection = 0;
        }
        return;
    }

    count = evoEngineSupportCount(evoPs2Support);''',
        'engine explicit network source selection')

# Insert own native network editor, not the legacy modal (known to lock the standalone frontend).
network = r'''
/* SD CEARA - network settings inside Evolution's own XMB screen. */
enum evo_network_row {
    EVO_NET_MODE = 0, EVO_NET_DHCP,
    EVO_NET_PS2_IP, EVO_NET_MASK, EVO_NET_GATEWAY, EVO_NET_DNS,
    EVO_NET_HOST_TYPE, EVO_NET_HOST, EVO_NET_PORT,
    EVO_NET_SHARE, EVO_NET_USER, EVO_NET_PASSWORD, EVO_NET_PREFIX,
    EVO_NET_SAVE, EVO_NET_SHOW_SMB, EVO_NET_SHOW_USB, EVO_NET_ROW_COUNT
};

static const char *const evoNetworkLabels[EVO_NET_ROW_COUNT] = {
    "SMB startup", "PS2 IP mode", "PS2 IP", "Subnet mask",
    "Gateway", "DNS", "Server address type", "SMB server", "SMB port",
    "Shared folder", "User", "Password", "Subfolder prefix",
    "Save configuration", "Open SMB games", "Return to USB games"
};

typedef struct {
    int mode, dhcp, netbios, ip[4], mask[4], gw[4], dns[4], server[4], port;
    char nbName[17], share[32], user[32], password[32], prefix[32];
} evo_network_state_t;
static evo_network_state_t evoNetworkDraft;
static int evoNetworkSelection;
static char evoNetworkNotice[116];

static void evoNetworkCopyIP(int dst[4], const int src[4])
{
    int i;
    for (i = 0; i < 4; i++) dst[i] = src[i];
}

static void evoNetworkFormatIP(char *out, size_t cap, const int addr[4])
{
    snprintf(out, cap, "%d.%d.%d.%d", addr[0], addr[1], addr[2], addr[3]);
}

static int evoNetworkParseIP(const char *s, int out[4])
{
    int a, b, c, d;
    char tail;
    if (sscanf(s, "%d.%d.%d.%d %c", &a, &b, &c, &d, &tail) != 4 ||
        a < 0 || a > 255 || b < 0 || b > 255 ||
        c < 0 || c > 255 || d < 0 || d > 255)
        return 0;
    out[0] = a; out[1] = b; out[2] = c; out[3] = d;
    return 1;
}

static void evoNetworkBegin(void)
{
    evo_network_state_t *n = &evoNetworkDraft;
    memset(n, 0, sizeof(*n));
    n->mode = gETHStartMode == START_MODE_DISABLED ? 0 : 1;
    n->dhcp = ps2_ip_use_dhcp;
    n->netbios = gPCShareAddressIsNetBIOS;
    evoNetworkCopyIP(n->ip, ps2_ip);
    evoNetworkCopyIP(n->mask, ps2_netmask);
    evoNetworkCopyIP(n->gw, ps2_gateway);
    evoNetworkCopyIP(n->dns, ps2_dns);
    evoNetworkCopyIP(n->server, pc_ip);
    n->port = gPCPort;
    snprintf(n->nbName, sizeof(n->nbName), "%s", gPCShareNBAddress);
    snprintf(n->share, sizeof(n->share), "%s", gPCShareName);
    snprintf(n->user, sizeof(n->user), "%s", gPCUserName);
    snprintf(n->password, sizeof(n->password), "%s", gPCPassword);
    snprintf(n->prefix, sizeof(n->prefix), "%s", gETHPrefix);
    evoNetworkSelection = 0;
    evoNetworkNotice[0] = '\0';
}

static void evoNetworkGetValue(int row, char *dst, size_t size)
{
    const evo_network_state_t *n = &evoNetworkDraft;
    dst[0] = '\0';
    switch (row) {
        case EVO_NET_MODE: snprintf(dst,size,"%s",n->mode ? "AUTO" : "OFF"); break;
        case EVO_NET_DHCP: snprintf(dst,size,"%s",n->dhcp ? "DHCP" : "STATIC"); break;
        case EVO_NET_PS2_IP: evoNetworkFormatIP(dst,size,n->ip); break;
        case EVO_NET_MASK: evoNetworkFormatIP(dst,size,n->mask); break;
        case EVO_NET_GATEWAY: evoNetworkFormatIP(dst,size,n->gw); break;
        case EVO_NET_DNS: evoNetworkFormatIP(dst,size,n->dns); break;
        case EVO_NET_HOST_TYPE: snprintf(dst,size,"%s",n->netbios ? "NETBIOS" : "IPv4"); break;
        case EVO_NET_HOST:
            if (n->netbios) snprintf(dst,size,"%s",n->nbName);
            else evoNetworkFormatIP(dst,size,n->server);
            break;
        case EVO_NET_PORT: snprintf(dst,size,"%d",n->port); break;
        case EVO_NET_SHARE: snprintf(dst,size,"%s",n->share); break;
        case EVO_NET_USER: snprintf(dst,size,"%s",n->user); break;
        case EVO_NET_PASSWORD: snprintf(dst,size,"%s",n->password[0] ? "********" : "(empty)"); break;
        case EVO_NET_PREFIX: snprintf(dst,size,"%s",n->prefix[0] ? n->prefix : "(root)"); break;
        case EVO_NET_SAVE: snprintf(dst,size,"%s","Save"); break;
        case EVO_NET_SHOW_SMB: snprintf(dst,size,"%s","Network source"); break;
        case EVO_NET_SHOW_USB: snprintf(dst,size,"%s","USB source"); break;
    }
}

static void evoNetworkSave(void)
{
    evo_network_state_t *n = &evoNetworkDraft;
    if (n->mode && (!n->share[0] || (n->netbios && !n->nbName[0]))) {
        snprintf(evoNetworkNotice,sizeof(evoNetworkNotice),
                 "Set the SMB share and server before enabling network.");
        sfxPlay(SFX_CANCEL);
        return;
    }
    gETHStartMode = n->mode ? START_MODE_AUTO : START_MODE_DISABLED;
    ps2_ip_use_dhcp = n->dhcp;
    gPCShareAddressIsNetBIOS = n->netbios;
    evoNetworkCopyIP(ps2_ip,n->ip);
    evoNetworkCopyIP(ps2_netmask,n->mask);
    evoNetworkCopyIP(ps2_gateway,n->gw);
    evoNetworkCopyIP(ps2_dns,n->dns);
    evoNetworkCopyIP(pc_ip,n->server);
    gPCPort = n->port;
    snprintf(gPCShareNBAddress,sizeof(gPCShareNBAddress),"%s",n->nbName);
    snprintf(gPCShareName,sizeof(gPCShareName),"%s",n->share);
    snprintf(gPCUserName,sizeof(gPCUserName),"%s",n->user);
    snprintf(gPCPassword,sizeof(gPCPassword),"%s",n->password);
    snprintf(gETHPrefix,sizeof(gETHPrefix),"%s",n->prefix);

    /* OPL native serializer writes conf_opl.cfg + conf_network.cfg. */
    const int saved = saveConfig(CONFIG_OPL | CONFIG_NETWORK, 0);
    snprintf(evoNetworkNotice,sizeof(evoNetworkNotice),"%s",
             saved ? "Saved. Restart Evolution to connect SMB." :
                     "Unable to save network settings.");
    sfxPlay(saved ? SFX_CONFIRM : SFX_CANCEL);
}

static void evoNetworkEdit(void)
{
    evo_network_state_t *n = &evoNetworkDraft;
    char temp[64];
    int *ip = NULL;
    char *dst = NULL;
    size_t cap = 0;
    int row = evoNetworkSelection;

    if (row == EVO_NET_MODE) { n->mode = !n->mode; sfxPlay(SFX_CURSOR); return; }
    if (row == EVO_NET_DHCP) { n->dhcp = !n->dhcp; sfxPlay(SFX_CURSOR); return; }
    if (row == EVO_NET_HOST_TYPE) { n->netbios = !n->netbios; sfxPlay(SFX_CURSOR); return; }
    if (row == EVO_NET_SAVE) { evoNetworkSave(); return; }
    if (row == EVO_NET_SHOW_SMB || row == EVO_NET_SHOW_USB) {
        evoEnginePreferNetwork(row == EVO_NET_SHOW_SMB);
        evoSection = EVO_LIBRARY;
        evoSetLibraryFilter(EVO_LIBRARY_PS2);
        evoFocus = EVO_FOCUS_CONTENT;
        sfxPlay(SFX_CONFIRM);
        return;
    }
    if (n->dhcp && row >= EVO_NET_PS2_IP && row <= EVO_NET_DNS) {
        snprintf(evoNetworkNotice,sizeof(evoNetworkNotice),"Disable DHCP to edit static IP fields.");
        return;
    }
    if (row == EVO_NET_PS2_IP) ip=n->ip;
    else if (row == EVO_NET_MASK) ip=n->mask;
    else if (row == EVO_NET_GATEWAY) ip=n->gw;
    else if (row == EVO_NET_DNS) ip=n->dns;
    else if (row == EVO_NET_HOST && !n->netbios) ip=n->server;

    if (ip) evoNetworkFormatIP(temp,sizeof(temp),ip);
    else if (row == EVO_NET_PORT) snprintf(temp,sizeof(temp),"%d",n->port);
    else {
        switch (row) {
            case EVO_NET_HOST: dst=n->nbName;cap=sizeof(n->nbName);break;
            case EVO_NET_SHARE:dst=n->share;cap=sizeof(n->share);break;
            case EVO_NET_USER:dst=n->user;cap=sizeof(n->user);break;
            case EVO_NET_PASSWORD:dst=n->password;cap=sizeof(n->password);break;
            case EVO_NET_PREFIX:dst=n->prefix;cap=sizeof(n->prefix);break;
            default:return;
        }
        /* Password is never pre-filled into the on-screen keyboard. */
        snprintf(temp,sizeof(temp),"%s",row==EVO_NET_PASSWORD ? "" : dst);
    }

    if (!guiShowKeyboard(temp, row==EVO_NET_HOST && n->netbios ? (int)sizeof(n->nbName) :
                         row==EVO_NET_SHARE || row==EVO_NET_USER ||
                         row==EVO_NET_PASSWORD || row==EVO_NET_PREFIX ? 32 : 40)) {
        readPads();
        return;
    }

    if (ip) {
        int parsed[4];
        if (!evoNetworkParseIP(temp,parsed))
            snprintf(evoNetworkNotice,sizeof(evoNetworkNotice),"Invalid IPv4 address.");
        else {
            evoNetworkCopyIP(ip,parsed);
            evoNetworkNotice[0]='\0';
        }
    } else if (row == EVO_NET_PORT) {
        int v=atoi(temp);
        if (v < 1 || v > 65535)
            snprintf(evoNetworkNotice,sizeof(evoNetworkNotice),"Port must be between 1 and 65535.");
        else { n->port=v; evoNetworkNotice[0]='\0'; }
    } else if (dst) {
        snprintf(dst,cap,"%s",temp);
        evoNetworkNotice[0]='\0';
    }
    readPads();
}

static void evoNetworkInput(void)
{
    if (getKeyOn(KEY_UP)) {
        evoNetworkSelection=(evoNetworkSelection+EVO_NET_ROW_COUNT-1)%EVO_NET_ROW_COUNT;
        sfxPlay(SFX_CURSOR);
    } else if (getKeyOn(KEY_DOWN)) {
        evoNetworkSelection=(evoNetworkSelection+1)%EVO_NET_ROW_COUNT;
        sfxPlay(SFX_CURSOR);
    } else if (getKeyOn(gSelectButton) || getKeyOn(KEY_RIGHT)) {
        evoNetworkEdit();
    } else if (getKeyOn(evoCancelButton()) || getKeyOn(KEY_LEFT)) {
        evoFocus=EVO_FOCUS_NAV;
        sfxPlay(SFX_CANCEL);
    }
}

'''
# Put after evoSetLibraryFilter function (identified by next function evoDrawNetwork).
replace('src/evo_ui.c',
        'static void evoDrawNetwork(void)\n{',
        network+'static void evoDrawNetwork(void)\n{',
        'inject standalone native SMB configuration editor')

# Draw native network rows with paging instead of passive status.
old='''static void evoDrawNetwork(void)
{
    char text[128];

    evoDrawText(174, 62, "NETWORK", evoColCyan);
    snprintf(text, sizeof(text), "Runtime state: %s", evoNetworkStateName(gNetworkStartup));
    evoDrawText(174, 104, text, evoColWhite);
    snprintf(text, sizeof(text), "SMB startup mode: %s", evoStartModeName(gETHStartMode));
    evoDrawText(174, 140, text, evoColWhite);
    snprintf(text, sizeof(text), "IP mode: %s", ps2_ip_use_dhcp ? "DHCP" : "Static");
    evoDrawText(174, 176, text, evoColWhite);
    snprintf(text, sizeof(text), "PS2 address: %d.%d.%d.%d",
             ps2_ip[0], ps2_ip[1], ps2_ip[2], ps2_ip[3]);
    evoDrawText(174, 212, text, evoColWhite);
    if (gNetworkStartup != 0 && gNetworkStartup >= ERROR_ETH_NOT_STARTED) {
        snprintf(text, sizeof(text), "Diagnostic code: %d", gNetworkStartup);
        evoDrawText(174, 248, text, evoColMuted);
    }
    evoDrawText(174, 304, "Network status is read-only in this build.", evoColMuted);
}'''
new='''static void evoDrawNetwork(void)
{
    char value[92], line[120];
    int i;
    const int first = evoNetworkSelection > 7 ? evoNetworkSelection - 7 : 0;
    evoDrawText(174, 62, "NETWORK / SMB", evoColCyan);
    for (i=first; i < EVO_NET_ROW_COUNT && i < first+8; ++i) {
        const int y = 98+(i-first)*28;
        const int selected = evoFocus == EVO_FOCUS_CONTENT && i == evoNetworkSelection;
        if (selected) {
            rmDrawRect(169,y-3,348,25,evoColPanelStrong);
            evoDrawOutline(169,y-3,348,25,evoColCyan);
        }
        evoNetworkGetValue(i,value,sizeof(value));
        evoDrawClippedText(178,y,172,evoNetworkLabels[i],selected ? evoColWhite : evoColMuted);
        evoDrawClippedText(353,y,155,value,selected ? evoColCyan : evoColWhite);
    }
    snprintf(line,sizeof(line),"SMB: %s | %s",evoStartModeName(gETHStartMode),
             evoNetworkStateName(gNetworkStartup));
    evoDrawSmallText(174,334,348,line,evoColMuted);
    evoDrawSmallText(174,357,348,
                     evoNetworkNotice[0] ? evoNetworkNotice :
                     "Up/Down choose | Confirm edit | Save & restart",
                     evoNetworkNotice[0] ? evoColCyan : evoColMuted);
}'''
replace('src/evo_ui.c',old,new,'render native SMB editor')
replace('src/evo_ui.c',
'''        case EVO_OPTION_NETWORK:
            evoSection = EVO_NETWORK;
            evoFocus = EVO_FOCUS_CONTENT;
            break;''',
'''        case EVO_OPTION_NETWORK:
            evoSection = EVO_NETWORK;
            evoFocus = EVO_FOCUS_CONTENT;
            evoNetworkBegin();
            break;''',
'options enter network editor')
replace('src/evo_ui.c',
'''        case EVO_NETWORK:
            /*
             * Do not enter the legacy modal network dialog from Evolution.
             * It shares the same foreground-ownership problem as UI config.
             */
            evoFocus = EVO_FOCUS_CONTENT;
            break;''',
'''        case EVO_NETWORK:
            evoNetworkBegin();
            evoFocus = EVO_FOCUS_CONTENT;
            break;''',
'nav enters native network editor')
replace('src/evo_ui.c',
'''    } else if (evoSection == EVO_SETTINGS) {
        if (getKeyOn(KEY_UP)) {''',
'''    } else if (evoSection == EVO_NETWORK) {
        evoNetworkInput();
    } else if (evoSection == EVO_SETTINGS) {
        if (getKeyOn(KEY_UP)) {''',
'network navigation/edit handler')
replace('src/evo_ui.c',
'''    if (evoSection != EVO_SETTINGS &&
        evoSection != EVO_MEMORY_CARDS &&''',
'''    if (evoSection != EVO_SETTINGS &&
        evoSection != EVO_NETWORK &&
        evoSection != EVO_MEMORY_CARDS &&''',
'keep network focus on edit')

print('Completed native NETWORK + SMB settings patch')