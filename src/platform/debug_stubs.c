/*
 * Contains six empty debug entry points in the DOS release. WinPrintf has a named Win16
 * counterpart; the other stub identities remain uncertain.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: resident code; segment 277D; complete original translation unit.
 * Windows: GR, from recorded function pairs in the Windows symbol inventory. Some pairs are HIGH
 * confidence, not confirmed.
 * Build profile: msc600ax; /AL /Os /Gs /Zi.
 *
 * Each stub is one RETF. Only WinPrintf has a named counterpart (HIGH);
 * the other stubs retain uncertain identities. Without /Gs each stub would be eight bytes.
 *
 * Descriptive symbol notes from DOS (names are ours):
 * debug_message_noop: root:277D:000B is one RETF.
 */

int far WinPrintf(char far *format, ...)
{
}

/*
 * Returns without emitting a debug message; the DOS debug-message hook has an empty body. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far debug_message_noop(void)
{
}

void far f_277D_000C(void)
{
}

void far f_277D_000D(void)
{
}

void far f_277D_000E(void)
{
}

void far f_277D_000F(void)
{
}
