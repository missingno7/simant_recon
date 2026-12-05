/*
 * Loads the fonts required by the display modes and provides empty driver hooks. The graphics
 * selector chooses these setup functions along with the raster driver.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: overlay section 20 (S20); segment 39C7; complete original translation unit.
 * Windows: none (DOS only), based on the platform-specific code or DOS release data.
 * Build profile: msc600ax; /AL /Os /Og /Oe /Gs /Zi.
 *
 * Descriptive symbol notes from DOS (names are ours):
 * gfx_hercules_setup_noop: S20:39C7:0000 is one RETF; gfx_select_driver_resources calls it after
 *   the hercules driver/font setup branch.
 * gfx_tandy_setup_noop: S20:39C7:0001 is one RETF; gfx_select_driver_resources calls it after
 *   the tandy driver/font setup branch.
 * gfx_mono480_setup_noop: S20:39C7:0002 is one RETF; gfx_select_driver_resources calls it after
 *   the mono480 driver/font setup branch.
 * gfx_mono350_setup_noop: S20:39C7:0003 is one RETF; gfx_select_driver_resources calls it after
 *   the mono350 driver/font setup branch.
 * gfx_planar320_setup_noop: S20:39C7:0004 is one RETF; gfx_select_driver_resources calls it
 *   after the planar320 driver/font setup branch.
 * gfx_planar640_setup_noop: S20:39C7:0005 is one RETF; gfx_select_driver_resources calls it
 *   after the planar640 driver/font setup branch.
 * gfx_vga256_setup_noop: S20:39C7:0006 is one RETF; gfx_select_driver_resources calls it after
 *   the vga256 driver/font setup branch.
 * gfx_planar640_font_noop: S20:39C7:0211 is one RETF; gfx_select_driver_resources calls it in
 *   modes 0 and 8 between planar init and the empty setup hook, where other modes load font
 *   resources.
 */

void far gfx_hercules_setup_noop(void)
{
}

/*
 * Returns without running a Tandy font setup routine; this driver hook has an empty DOS body. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far gfx_tandy_setup_noop(void)
{
}

/*
 * Returns without running the 640?480 monochrome font setup hook; the DOS body is empty. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far gfx_mono480_setup_noop(void)
{
}

/*
 * Returns without running the 640?350 monochrome font setup hook; the DOS body is empty. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far gfx_mono350_setup_noop(void)
{
}

/*
 * Returns without additional font setup for the 320?200 planar mode; the DOS body is empty. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far gfx_planar320_setup_noop(void)
{
}

/*
 * Returns without additional font setup for the planar 640-line mode; the DOS body is empty. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far gfx_planar640_setup_noop(void)
{
}

/*
 * Returns without additional font setup for VGA256 mode; the DOS body is empty. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far gfx_vga256_setup_noop(void)
{
}

void far o20_39C7_0007(void)
{
}

extern char far * far * far db_LoadObject(int object, int kind);
extern char far * near gfx_primary_font_offset;
extern char far * near gfx_secondary_font;
extern void far db_UnhookObject(int object, int kind);

/*
 * Load font objects 14h/15h for the Hercules driver.
 */
void far gfx_load_fonts_hercules(void)
{
    gfx_primary_font_offset = *db_LoadObject(0x14, 9);
    gfx_secondary_font = *db_LoadObject(0x15, 9);
    db_UnhookObject(0x14, 9);
    db_UnhookObject(0x15, 9);
}

extern int far printf(char far *format, ...);
extern void far Punt(char far *fmt, ...);

/*
 * Load font objects 14h/13h for the Tandy driver.
 */
void far gfx_load_fonts_tandy(void)
{
    char far * far *p;
    char far * far *q;

    p = db_LoadObject(0x14, 9);
    gfx_secondary_font = *p;
    q = db_LoadObject(0x13, 9);
    gfx_primary_font_offset = *q;
    if (q == 0 || p == 0) {
        printf("Could not find fonts");
        Punt("Could not find fonts!");
    }
    db_UnhookObject(0x14, 9);
    db_UnhookObject(0x13, 9);
}

/*
 * Load font objects 14h/15h for the 480-line monochrome driver.
 */
void far gfx_load_fonts_mono_480(void)
{
    gfx_primary_font_offset = *db_LoadObject(0x14, 9);
    gfx_secondary_font = *db_LoadObject(0x15, 9);
    db_UnhookObject(0x14, 9);
    db_UnhookObject(0x15, 9);
}

/*
 * Load font objects 14h/15h for the 350/400-line monochrome drivers.
 */
void far gfx_load_fonts_mono_350_400(void)
{
    gfx_primary_font_offset = *db_LoadObject(0x14, 9);
    gfx_secondary_font = *db_LoadObject(0x15, 9);
    db_UnhookObject(0x14, 9);
    db_UnhookObject(0x15, 9);
}

extern int far WinPrintf(char far * fmt, ...);

/*
 * Install font object 13h for the 320-pixel planar driver if available.
 */
void far gfx_load_font_planar_320(void)
{
    char far * far *p;

    p = db_LoadObject(0x13, 9);
    if (p) {
        WinPrintf("\nFont loaded!");
        gfx_primary_font_offset = *p;
        db_UnhookObject(0x13, 9);
    }
}

/*
 * Returns without changing the planar 640-line font state; this selected hook is empty in DOS. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far gfx_planar640_font_noop(void)
{
}

/*
 * Load font objects 14h/13h for the 256-colour VGA driver.
 */
void far gfx_load_fonts_vga256(void)
{
    char far * far *p;
    char far * far *q;

    p = db_LoadObject(0x14, 9);
    gfx_secondary_font = *p;
    q = db_LoadObject(0x13, 9);
    gfx_primary_font_offset = *q;
    if (q == 0 || p == 0) {
        printf("Could not find fonts");
        Punt("Could not find fonts!");
    }
    db_UnhookObject(0x14, 9);
    db_UnhookObject(0x13, 9);
}

void far o20_39C7_02A8(void)
{
}
