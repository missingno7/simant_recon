/*
 * Contains one empty far Pascal entry taking an integer. A caller passes one before exiting, but
 * the original purpose of the hook is not established.
 * The opaque or residual file name is retained; folder placement is ours (inferred).
 * DOS: resident code; segment 00DE; complete original translation unit.
 * Windows: unknown; no confirmed function pair identifies a symbol group.
 * Build profile: msc600ax; /AL /Os /Zi.
 *
 * Descriptive symbol notes from DOS (names are ours):
 * app_exit_hook_noop: root:00DE:000A ignores its Pascal integer argument and returns with RETF 2
 *   after the stack check; app_cleanup_and_exit passes 1 before exit.
 */

void far pascal app_exit_hook_noop(int code)
{
}
