#include "menu_globals.h"

PortableMenuSourceRecordView g_menu_view;
extern char ***menu_resource_tables;

void sim_menu_globals_release(void)
{
    portable_menu_source_record_view_release(&g_menu_view);
    menu_resource_tables = NULL;
}
