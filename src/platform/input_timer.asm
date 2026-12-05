; Implements DOS mouse, keyboard and timer services. It owns the input queues, hot boxes, cursor
; save buffer and interrupt handlers.
; File name and folder are ours, inferred from the DOS routines or storage defined here.
; DOS: resident code; segment 1B73; complete original translation unit.
; Windows: GR, from recorded function pairs in the Windows symbol inventory.
; Build profile: masm510; /Mx.
;
; Mouse, keyboard and timer services: INT 33h mouse driver interface, mouse event
; queue, hot-box (screen region) lists, cursor drawing, and the INT 08h / INT 09h /
; INT 15h(4Fh) handlers.  Root module, code frame 1B73, linear 1B736-1C62B
; (the object starts at frame offset 0006, after module 1B4E).
;
; Genuine assembly (rules ASM-1, ASM-2): interrupt handlers that end in iret or chain
; with jmp dword ptr cs:[old vector] and switch to private stacks in DGROUP, variables
; and an iret stub in the code segment (the stub is installed as the INT 33h vector by
; writing the IVT directly), "in al,60h", near procs returning flags (stc/clc), far
; procs entered with push cs / call near, frames saved "push si; push di", dead code
; after unconditional jumps (081D, 089A) and a NOP-aligned entry label (0D4B).
; The module owns DGROUP 432A-54D0 (mouse state, cursor save-under buffer, handler
; stacks, key tables, queue descriptors) and the far queue segment at 5071.
;
; Descriptive symbol notes from DOS (names are ours):
; timer_wait_countdown_units: root:1B73 code-state tmr_countdown word.
;   timer_start_countdown/timer_wait_countdown store supplied units; INT08h subtracts 5, floors
;   at zero; timer_countdown_done tests zero. Thus units are fifths of a BIOS tick, not BIOS
;   ticks.
; mouse_force_mickey_mode: IBMInitStuff sets /b or BUG=MSMOUSE; mouse_initialize_driver enters
;   the mickey-mode branch when nonzero, even if INT33 driver version is not 0700h.
; kbd_pointer_suppressed: text_entry sets 1 during text editing and clears it on exit; INT08h
;   tests this byte before showing the keyboard-driven pointer.
; kbd_clear_numlock_on_poll: kbd_enable/disable_mouse_emulation set this flag; kbd_poll_bios_key
;   clears BIOS NumLockState when nonzero.
; mouse_callback_stack_top: platform/input_timer.asm: mouse_event_callback switches SS to DGROUP
;   and SP to this label before refreshing cursor/callback processing.
; input_timer_stack_top: platform/input_timer.asm: INT08 handler saves interrupted SS:SP,
;   switches to DGROUP:this label and restores the saved pair on exit.
; kbd_scan_hook_stack_top: platform/input_timer.asm: INT09/INT15 scan hooks switch to
;   DGROUP:this label; the preceding allocation is their shared private stack.
; mouse_callback_saved_ss: platform/input_timer.asm: mouse_event_callback saves/restores SS here
;   while using its private stack.
; mouse_callback_saved_sp: platform/input_timer.asm: mouse_event_callback saves/restores SP here
;   while using its private stack.
; input_timer_saved_ss: platform/input_timer.asm: INT08 saves/restores interrupted SS here while
;   using its private stack.
; input_timer_saved_sp: platform/input_timer.asm: INT08 saves/restores interrupted SP here while
;   using its private stack.
; input_proximity_regions: input_register/remove_proximity_rect use this hotbox queue with event
;   callback input_enqueue_event_args.
; input_object_hit_regions: input_register/remove_object_rect, input_get_object_hit_rect and
;   button tracking use this hotbox queue.
; input_cursor_regions: cursor-region prepend/append/remove and screen-capture wrappers use this
;   hotbox queue; cursor drawing tests its identity when hiding/showing.
; kbd_int09_seen_flag: INT09 hook stores 1; INT15 hook loads it then XORs DL,DL before
;   conditional jump, so its branch cannot test the loaded value. Legacy ineffective test
;   retained; fallback intent unknown.
; kbd_saved_bios_bit_20: input_install_hooks saves BIOS keyboard-flags bit 20h;
;   input_remove_hooks restores that bit while preserving the other current bits.
; mouse_hide_transition_count: mouse_hide_cursor increments this 32-bit counter only on the
;   accepted positive-show-level hide path, carrying low-word overflow.
; mouse_show_call_count: mouse_show_cursor increments this 32-bit counter at entry, with carry
;   into the high word.
; mouse_refresh_call_count: mouse_refresh_cursor increments this 32-bit counter at entry, with
;   carry into the high word.
; mouse_cursor_initialized: mouse_initialize_driver stores 1; mouse_set_cursor_bitmaps tests it
;   before setting cursor_drawn_flag.
; kbd_pointer_dx: Scan handlers store signed horizontal step byte; input timer adds optional dx
;   bias, applies acceleration shift and clamps new pixel x to screen.
; kbd_pointer_dy: Scan handlers store signed vertical step byte; input timer adds optional dy
;   bias, applies acceleration shift and clamps new pixel y to screen.
; kbd_pointer_accel_shift: Input timer increments at tick_phase 4,10,28 then uses it as SHL
;   count for x/y movement; scan processing resets it to zero.
; kbd_pointer_dx_bias: Input timer adds this byte to keyboard x step before scaling;
;   disable_mouse_emulation clears it.
; kbd_pointer_dy_bias: Input timer adds this byte to keyboard y step before scaling;
;   disable_mouse_emulation clears it.
; mouse_driver_type: mouse_initialize_driver stores zero for absent driver, else INT33h/24h CH
;   or fallback 2; mouse_update_position_regs issues INT33h/4 only when this byte is nonzero.
; input_hook_install_depth: input_install_hooks increments this byte; input_remove_hooks
;   decrements a nonzero value before restoring vectors.
; input_hotbox_dispatch_table: Far queue pointer/event-mask records, six-byte stride,
;   initialized with Queue0, proximity, object-hit, null and cursor queues.
; cursor_region_queue_pointer: Last far pointer of input hotbox dispatch table, initially
;   cursor-region queue; mouse_show_cursor and mouse_refresh_cursor load it for cursor
;   shape/callback hit testing.
; input_event_write_index: Word at ring-state+2, advanced with modulus before event write.
; input_event_read_index: Word at ring-state+4, advanced with modulus before event dequeue;
;   enqueue tests next-write against it for full ring.
; mouse_event_callback_mask: hotbox_initialize_dispatch writes 1Fh; mouse_event_callback tests
;   its event-mask AH against this byte before the near callback.
; mouse_event_near_callback: hotbox_initialize_dispatch stores OFFSET hotbox_dispatch_event;
;   mouse_event_callback invokes this near pointer when its mask matches.
; input_event_buffer_offset: Near buffer offset at ring-state+12; enqueue/dequeue add index*16
;   and copy the event.

_DATA	segment word public 'DATA'
	extrn	_gfx_clip_left_pixels:byte
	extrn	_gfx_clip_right_pixels:byte
	extrn	_gfx_saved_rect_transfer_active:byte
	extrn	_cursor_custom_image_handle:byte
	extrn	_cursor_custom_mask_handle:byte
	extrn	_cursor_alternate_image_handle:byte
	extrn	_cursor_alternate_mask_handle:byte
	extrn	_gfx_screen_width_pixels:byte
	extrn	_gfx_screen_height_pixels:byte
	extrn	_gfx_raster_operation:byte
	extrn	_gfx_cursor_draw_lock:byte
	extrn	__foreColor:byte
	extrn	_gfx_background_colour:byte
	extrn	_gfx_fill_pattern:byte
	extrn	_clip_active_list_offset:byte
	extrn	_clip_active_list_segment:byte
	extrn	_input_event_ring_modulus:byte
	extrn	_input_event_ring_state:byte
	extrn	_input_event_write_index:byte
	extrn	_input_event_read_index:byte
	extrn	_g_5FF8:byte
	extrn	_mouse_event_callback_mask:byte
	extrn	_mouse_event_near_callback:byte
	extrn	_input_event_buffer_offset:byte
	extrn	_mouse_button_state:byte
	extrn	_mouse_x_pixels:byte
	extrn	_mouse_y_pixels:byte
	extrn	_gfx_set_attributes_hook:byte
	extrn	_gfx_capture_rect_hook:byte
	extrn	_gfx_set_xor_hook:byte
	extrn	_gfx_set_and_hook:byte
	extrn	_gfx_set_copy_hook:byte
	extrn	_gfx_set_raster_op_hook:byte
	extrn	_gfx_screen_clip_list:byte
; ---- the module's DGROUP data (DGROUP 432A-54D0) -----------------------------------
	public	_mouse_force_mickey_mode, _cursor_drawn_flag, _cursor_update_lock, _cursor_drawn_left, _cursor_drawn_top, _cursor_drawn_bottom, _cursor_drawn_right
	public	_cursor_show_level, _kbd_pointer_suppressed, _kbd_clear_numlock_on_poll
; IBMInitStuff sets /b or BUG=MSMOUSE; mouse_initialize_driver enters the
; mickey-mode branch when nonzero, even if INT33 driver version is not 0700h.
_mouse_force_mickey_mode		db	0		; set by IBMInitStuff (/b option or BUG=MSMOUSE)
; INT09 hook stores 1; INT15 hook loads it then XORs DL,DL before conditional
; jump, so its branch cannot test the loaded value. Legacy ineffective test
; retained; fallback intent unknown.
_kbd_int09_seen_flag		db	0
; mouse_mickey_callback arithmetic-shifts SI, subtracts this saved value to
; obtain motion delta and stores the shifted count for the next callback. DOS:
; root:1B73:03EE mouse_mickey_callback.
_mouse_last_half_mickeys_x		dw	0		; last mickey count x
; mouse_mickey_callback arithmetic-shifts DI, subtracts this saved value and
; updates it before adding the delta to mouse y. DOS: root:1B73:03EE
; mouse_mickey_callback.
_mouse_last_half_mickeys_y		dw	0		; last mickey count y
		db	0
; input_timer clears it while restoring the cursor, sets it after
; installing/drawing cursor data, and raster paths test it before touching
; overlapping pixels. DOS: S00:31AD:001C gfx_planar_dither_box_raw,
; S00:31AD:013A gfx_planar_pattern_box_raw, S00:31AD:0394
; gfx_planar_invert_box_raw.
_cursor_drawn_flag		db	0		; cursor drawn flag (read by the display drivers)
; Show clears this byte; hide sets 1. The hidden-cursor timer branch shifts
; right and retries show when the result reaches zero, then stores 1.
; Known writers only produce 0/1; a longer intended delay is not established.
_cursor_reshow_shift_state		db	0
; input_timer increments/decrements it around event dispatch; mouse and raster
; paths test it before drawing or restoring the cursor. DOS: S00:31AD:001C
; gfx_planar_dither_box_raw, S00:31AD:013A gfx_planar_pattern_box_raw,
; S00:31AD:0394 gfx_planar_invert_box_raw.
_cursor_update_lock		db	0		; cursor update lock (display drivers)
; mouse_draw_default_cursor tests this word before comparing pointer x/y with
; the four following bounds and selecting the alternate cursor bitmaps. DOS:
; root:1B73:0DA4 mouse_draw_default_cursor.
_cursor_alternate_rect_active		dw	0		; hide rectangle active
; mouse_draw_default_cursor compares mouse x against this word and rejects
; alternate cursor selection when x is less. DOS: root:1B73:0DA4
; mouse_draw_default_cursor.
_cursor_alternate_rect_left		dw	0		; hide rectangle left, top, right, bottom
; mouse_draw_default_cursor compares mouse y against this word and rejects
; alternate cursor selection when y is less. DOS: root:1B73:0DA4
; mouse_draw_default_cursor.
_cursor_alternate_rect_top		dw	0
; mouse_draw_default_cursor rejects the alternate cursor when mouse x exceeds
; this word. DOS: root:1B73:0DA4 mouse_draw_default_cursor.
_cursor_alternate_rect_right		dw	0
; mouse_draw_default_cursor rejects the alternate cursor when mouse y exceeds
; this word. DOS: root:1B73:0DA4 mouse_draw_default_cursor.
_cursor_alternate_rect_bottom		dw	0
; input_install_hooks saves BIOS keyboard-flags bit 20h; input_remove_hooks
; restores that bit while preserving the other current bits. Older
; button-state comment was misleading.
_kbd_saved_bios_bit_20		db	0		; saved BIOS keyboard flags bit 20h
		db	0
; mouse_draw_default_cursor rounds mouse x down to eight pixels, stores it
; here and uses it for screen save; raster overlap checks read it. DOS:
; S00:31AD:001C gfx_planar_dither_box_raw, S00:31AD:013A
; gfx_planar_pattern_box_raw, S00:31AD:0394 gfx_planar_invert_box_raw.
_cursor_drawn_left		dw	0		; cursor x, y (display drivers)
; mouse_draw_default_cursor stores mouse y here before capturing the screen
; under the cursor; raster overlap checks read it. DOS: S00:31AD:001C
; gfx_planar_dither_box_raw, S00:31AD:013A gfx_planar_pattern_box_raw,
; S00:31AD:0394 gfx_planar_invert_box_raw.
_cursor_drawn_top		dw	0
; mouse_draw_default_cursor stores mouse y plus the selected cursor height
; here and supplies that bottom to the screen-capture callback. DOS:
; S00:31AD:001C gfx_planar_dither_box_raw, S00:31AD:013A
; gfx_planar_pattern_box_raw, S00:31AD:0394 gfx_planar_invert_box_raw.
_cursor_drawn_bottom		dw	0
; mouse_draw_default_cursor stores the aligned x plus selected width plus
; seven and passes it to screen capture; raster overlap tests read the same
; bound. DOS: S00:31AD:001C gfx_planar_dither_box_raw, S00:31AD:013A
; gfx_planar_pattern_box_raw, S00:31AD:0394 gfx_planar_invert_box_raw.
_cursor_drawn_right		dw	0
; mouse_set_cursor_bitmaps reads the first word of its second far parameter
; and stores it here. DOS: root:1B73:01E1 mouse_set_cursor_bitmaps.
_cursor_bitmap_width		dw	16h		; cursor image width, height
; mouse_set_cursor_bitmaps reads the word at plus two of its second far
; parameter and stores it here. DOS: root:1B73:01E1 mouse_set_cursor_bitmaps.
_cursor_bitmap_height		dw	16h
		dw	32h
; mouse_hide_cursor increments this 32-bit counter only on the accepted
; positive-show-level hide path, carrying low-word overflow. No source reader
; found.
_mouse_hide_transition_count		dd	0		; event counters
; mouse_show_cursor increments this 32-bit counter at entry, with carry into
; the high word. No source reader found.
_mouse_show_call_count		dd	0
; mouse_refresh_cursor increments this 32-bit counter at entry, with carry
; into the high word. No source reader found.
_mouse_refresh_call_count		dd	0
; mouse_initialize_driver stores 1; mouse_set_cursor_bitmaps tests it before
; setting cursor_drawn_flag. No later reset is found in canonical source.
_mouse_cursor_initialized		dw	0
		dw	3 dup (0)
; Scan handlers store signed horizontal step byte; input timer adds optional
; dx bias, applies acceleration shift and clamps new pixel x to screen.
; disable_mouse_emulation clears it.
_kbd_pointer_dx		db	0		; keyboard cursor step x, y
; Scan handlers store signed vertical step byte; input timer adds optional dy
; bias, applies acceleration shift and clamps new pixel y to screen.
; disable_mouse_emulation clears it.
_kbd_pointer_dy		db	0
; Input timer increments at tick_phase 4,10,28 then uses it as SHL count for
; x/y movement; scan processing resets it to zero. Byte shift count, not a
; velocity itself.
_kbd_pointer_accel_shift		db	0
; input_timer increments it on show and decrements it on hide, and
; cursor/raster paths test it before drawing or restoring the cursor. DOS:
; S00:31AD:001C gfx_planar_dither_box_raw, S00:31AD:013A
; gfx_planar_pattern_box_raw, S00:31AD:0394 gfx_planar_invert_box_raw.
_cursor_show_level		db	0		; cursor show level (display drivers)
; text_entry sets 1 during text editing and clears it on exit; INT08h tests
; this byte before showing the keyboard-driven pointer. Does not disable
; keyboard input.
_kbd_pointer_suppressed		db	0
		db	0
; Input timer adds this byte to keyboard x step before scaling;
; disable_mouse_emulation clears it. No nonzero writer found, no additional
; motion source claimed.
_kbd_pointer_dx_bias		db	0
; Input timer adds this byte to keyboard y step before scaling;
; disable_mouse_emulation clears it. No nonzero writer found, no additional
; motion source claimed.
_kbd_pointer_dy_bias		db	0
SaveUnder	db	2596 dup (0)	; screen bytes under the cursor
; mouse_set_cursor_bitmaps stores its second far argument here; cursor
; rendering copies it to the pointer later passed to GPutImg. The C parameter
; labels do not establish image/mask identity. DOS: root:1B73:01E1
; mouse_set_cursor_bitmaps, root:1B73:0DA4 mouse_draw_default_cursor.
_cursor_putimg_bitmap_pointer		dd	0		; cursor image
; mouse_set_cursor_bitmaps stores its first far argument here; cursor
; rendering copies it to the pointer later passed to GPutPic. The operation
; names avoid inferring bitmap semantics from parameter labels. DOS:
; root:1B73:01E1 mouse_set_cursor_bitmaps, root:1B73:0DA4
; mouse_draw_default_cursor.
_cursor_putpic_bitmap_pointer		dd	0		; cursor mask
; mouse_draw_default_cursor initializes it from g_4D8E, may replace it with
; alternate cursor data, and passes it to GPutImg. DOS: root:1B73:0DA4
; mouse_draw_default_cursor.
_cursor_selected_putimg_pointer		dd	0
; mouse_draw_default_cursor initializes it from g_4D92, may replace it with
; alternate data, and passes it to GPutPic. DOS: root:1B73:0DA4
; mouse_draw_default_cursor.
_cursor_selected_putpic_pointer		dd	0
; mouse_draw_default_cursor copies the header word at plus two here and adds
; it to mouse y for the screen-save rectangle. DOS: root:1B73:0DA4
; mouse_draw_default_cursor.
_cursor_selected_height		dw	0
; mouse_draw_default_cursor copies the header's first word here and adds it to
; the aligned x coordinate for screen capture. DOS: root:1B73:0DA4
; mouse_draw_default_cursor.
_cursor_selected_width		dw	0
; input_timer initializes this word to DGROUP:SaveUnder and pushes it as the
; destination when saving the cursor background and as the source during
; restore. DOS: root:1B73:0D4C mouse_default_cursor_action, root:1B73:0DA4
; mouse_draw_default_cursor.
_cursor_save_under_offset		dw	DGROUP:SaveUnder
; mouse_initialize_driver stores zero for absent driver, else INT33h/24h CH or
; fallback 2; mouse_update_position_regs issues INT33h/4 only when this byte
; is nonzero.
_mouse_driver_type		db	0
; input_timer saves the selected record BX here and reads it during dispatch;
; cursor selection tests zero to distinguish an absent hot box. DOS:
; root:1B73:00D9 mouse_show_cursor, root:1B73:0122 mouse_cursor_action,
; root:1B73:04BB mouse_refresh_cursor.
_cursor_current_hotbox_offset		dw	0		; current hot-box record
		db	0
; private stacks of the interrupt handlers (sp is loaded with the label above each one)
		dw	80h
		db	512 dup (0)
; platform/input_timer.asm: mouse_event_callback switches SS to DGROUP and SP
; to this label before refreshing cursor/callback processing.
_mouse_callback_stack_top		dw	80h
		db	512 dup (0)
; platform/input_timer.asm: INT08 handler saves interrupted SS:SP, switches to
; DGROUP:this label and restores the saved pair on exit.
_input_timer_stack_top		dw	80h
		db	512 dup (0)
; platform/input_timer.asm: INT09/INT15 scan hooks switch to DGROUP:this
; label; the preceding allocation is their shared private stack.
_kbd_scan_hook_stack_top		dw	80h
; input_timer stores SP before switching to its callback stack and restores it
; afterwards, paired with the following SS word. DOS: root:1B73:065A
; kbd_int15_scan_hook, root:1B73:06E3 kbd_int09_hook.
_input_callback_saved_sp		dw	0		; saved sp, ss
; input_timer stores SS before switching stacks and restores it together with
; the preceding saved SP. DOS: root:1B73:065A kbd_int15_scan_hook,
; root:1B73:06E3 kbd_int09_hook.
_input_callback_saved_ss		dw	0
; platform/input_timer.asm: mouse_event_callback saves/restores SS here while
; using its private stack.
_mouse_callback_saved_ss		dw	0
; platform/input_timer.asm: mouse_event_callback saves/restores SP here while
; using its private stack.
_mouse_callback_saved_sp		dw	0
; platform/input_timer.asm: INT08 saves/restores interrupted SS here while
; using its private stack.
_input_timer_saved_ss		dw	0
; platform/input_timer.asm: INT08 saves/restores interrupted SP here while
; using its private stack.
_input_timer_saved_sp		dw	0
; input_install_hooks increments this byte; input_remove_hooks decrements a
; nonzero value before restoring vectors. Nesting does not suppress every
; install/restore, so no balanced refcount guarantee.
_input_hook_install_depth		db	0
; kbd_enable/disable_mouse_emulation set this flag; kbd_poll_bios_key clears
; BIOS NumLockState when nonzero. Its concrete effect is the BIOS flag
; operation.
_kbd_clear_numlock_on_poll		db	1
; mouse_hide_cursor loads this MouseHide < 0 literal on its visibility-level
; underflow branch. DOS: root:1B73:0196 mouse_hide_cursor.
_cursor_hide_underflow_message		db	10h, 'MouseHide < 0', 0
; input_timer updates this table in the keyboard interrupt, clears it to 0x80
; during reset and kbd_scan_state indexes it. DOS: root:1B73:0747
; kbd_process_scan, root:1B73:0A30 kbd_scan_state, root:1B73:0A6C
; kbd_enable_mouse_emulation.
_kbd_scan_code_state		db	128 dup (80h)	; key state per scan code
; input_timer scans this table for the incoming scan code then uses the
; matching index for the keypad handler jump table. DOS: root:1B73:0747
; kbd_process_scan.
_kbd_keypad_scan_codes		db	48h, 50h, 4Bh, 4Dh, 47h, 4Fh, 49h, 51h, 4Ch, 52h	; cursor keypad scan codes
		db	53h, 39h, 3Bh, 19h, 4Eh, 4Ah, 13h, 2Ch, 0
; input_timer doubles the matched index and jumps through this word table to
; the corresponding keypad movement handler. DOS: root:1B73:0747
; kbd_process_scan.
_kbd_keypad_handler_table		dw	L08AB, L08C0, L08FA, L08DF, L0946, L095E, L0979, L0990	; their handlers
		dw	L092F, L09AF, L09C2, L09AF, L0803, L0821, L0834, L084B
		dw	L0862, L0877
; Far queue pointer/event-mask records, six-byte stride, initialized with
; Queue0, proximity, object-hit, null and cursor queues. Dispatch/hit code
; indexes the records; no separate queue ownership claim.
_input_hotbox_dispatch_table		dd	Queue0		; event queues: count word, capacity at -2, 18-byte entries
		dw	0FFh
		dd	_input_proximity_regions
		dw	0FFh
		dd	_input_object_hit_regions
		dw	1Eh
		dd	0
; Last far pointer of input hotbox dispatch table, initially cursor-region
; queue; mouse_show_cursor and mouse_refresh_cursor load it for cursor
; shape/callback hit testing.
_cursor_region_queue_pointer		dd	_input_cursor_regions
		dw	1Fh
; hotbox insertion selects this literal HotBox overflow at its overflow
; failure site. DOS: root:1B73:0AC3 hotbox_append.
_input_hotbox_overflow_message		db	'HotBox overflow', 0
; input_timer's cursor rendering failure path loads this MouseError literal
; before its diagnostic call. DOS: root:1B73:0D4C mouse_default_cursor_action.
_cursor_error_message		db	'MouseError**********************', 0
_DATA	ends
DGROUP	group	_DATA

; ---- event and hot-box queues (far data) ---------------------------------------------
QUEUE_DATA	segment para public 'FAR_DATA'
	public	_input_proximity_regions, _input_object_hit_regions, _input_cursor_regions
		dw	4
Queue0		dw	0
		db	5 * 18 dup (0)
		dw	47
; input_register/remove_proximity_rect use this hotbox queue with event
; callback input_enqueue_event_args. Count word followed by 18-byte records;
; capacity word 47 immediately precedes it.
_input_proximity_regions	dw	0
		db	48 * 18 dup (0)
		dw	47
; input_register/remove_object_rect, input_get_object_hit_rect and button
; tracking use this hotbox queue. Count word then 18-byte records; capacity
; word 47 precedes it.
_input_object_hit_regions	dw	0
		db	48 * 18 dup (0)
		dw	9
; cursor-region prepend/append/remove and screen-capture wrappers use this
; hotbox queue; cursor drawing tests its identity when hiding/showing. Count
; then 18-byte records, capacity word 9 preceding.
_input_cursor_regions	dw	0
		db	10 * 18 dup (0)
		dw	5
QUEUE_DATA	ends

	extrn	_Punt:far
	extrn	_GPutPic:far
	extrn	_GPutImg:far
	extrn	_debug_message_noop:far
	extrn	_puts:far

MOUSE_TEXT	segment word public 'CODE'
	assume	cs:MOUSE_TEXT, ds:DGROUP

	public	_TickCount
	public	_mouse_absent_driver_iret
	public	_mouse_remove_absent_stub
	public	_mouse_initialize_driver
	public	_mouse_show_cursor
	public	_mouse_cursor_action
	public	_mouse_hide_cursor
	public	_mouse_begin_screen_access
	public	_mouse_end_screen_access
	public	_mouse_set_cursor_bitmaps
	public	_mouse_set_mickey_ratio
	public	_mouse_set_double_speed
	public	_input_install_hooks
	public	_input_remove_hooks
	public	_input_enqueue_event_args
	public	_input_event_count
	public	_input_pop_event
	public	_input_enqueue_event
	public	_mouse_mickey_callback
	public	_mouse_event_callback
	public	_mouse_refresh_cursor
	public	_input_noop_050e
	public	_input_noop_050f
	public	_input_noop_0510
	public	_timer_disable_tick_count
	public	_timer_enable_tick_count
	public	_timer_input_interrupt
	public	_kbd_int15_scan_hook
	public	_kbd_int09_hook
	public	_kbd_process_scan
	public	_mouse_set_position
	public	_mouse_refresh_position
	public	_mouse_update_position_regs
	public	_kbd_dispatch_pointer_action
	public	_kbd_scan_state
	public	_kbd_disable_mouse_emulation
	public	_kbd_enable_mouse_emulation
	public	_hotbox_find_id
	public	_hotbox_initialize_dispatch
	public	_hotbox_append
	public	_hotbox_prepend
	public	_hotbox_remove_id
	public	_hotbox_contains_pointer
	public	_hotbox_pointer_hit_id
	public	_hotbox_get_rect
	public	_hotbox_center_pointer
	public	_hotbox_dispatch_event
	public	_hotbox_hit_and_callback
	public	_mouse_default_cursor_action
	public	_mouse_draw_default_cursor
	public	_kbd_scroll_lock_state

; code-segment variables (addressed cs:, shared with the interrupt handlers)
	public _timer_wait_countdown_units
; root:1B73 code-state tmr_countdown word.
; timer_start_countdown/timer_wait_countdown store supplied units; INT08h
; subtracts 5, floors at zero; timer_countdown_done tests zero. Thus units are
; fifths of a BIOS tick, not BIOS ticks.
_timer_wait_countdown_units label word
tmr_countdown	dw	0		; INT 08h: decremented by 5 per tick, floor 0
mickey_mode	db	0		; set when the driver reports version 7.00: handler works in mickeys
		db	0
old_int08	dd	0
tick_phase	dw	0		; ticks since the last keyboard cursor step
kbd_hook_on	db	1		; keyboard handlers active
tick_count_on	db	1		; TickCount advances
tick_count	dd	0		; returned by TickCount
kbd_busy	db	0		; INT 09h/15h reentrancy
		db	0
mouse_busy	db	0		; event handler reentrancy
timer_busy	db	0		; INT 08h reentrancy
shift_state	db	0		; bit 0/1: right/left shift (from the scan codes), bit 7: button bit
last_shift	db	0
old_int09	dd	0
old_int15	dd	0

; INT 33h vector target installed when no mouse driver is loaded
_mouse_absent_driver_iret	proc	far
	iret
_mouse_absent_driver_iret	endp

; remove the INT 33h iret stub from the IVT if it is still installed
_mouse_remove_absent_stub	proc	far
	xor ax, ax
	mov es, ax
	cmp word ptr es:[0CCh], offset _mouse_absent_driver_iret
	jne L0045
	cmp word ptr es:[0CEh], MOUSE_TEXT
	jne L0045
	xor ax, ax
	mov word ptr es:[0CEh], ax
	mov word ptr es:[0CCh], ax
L0045:
	retf
_mouse_remove_absent_stub	endp

; mouse init: detect the INT 33h driver (installing the iret stub if the vector is empty), set range, centre the cursor
_mouse_initialize_driver	proc	far
	mov ax, 24h
	xor bx, bx
	int 33h
	cmp bx, 700h
	je L005A
	test byte ptr _mouse_force_mickey_mode, 0FFh
	je L006A
L005A:
	mov byte ptr cs:mickey_mode, 1
	xor ax, ax
	mov es, ax
	mov byte ptr es:[449h], 50h
L006A:
	xor ax, ax
	mov es, ax
	mov ax, word ptr es:[0CCh]
	or ax, word ptr es:[0CEh]
	jne L0087
	mov ax, MOUSE_TEXT
	mov word ptr es:[0CEh], ax
	mov ax, offset _mouse_absent_driver_iret
	mov word ptr es:[0CCh], ax
L0087:
	xor ax, ax
	int 33h
	and ax, ax
	je L00BA
	xor cx, cx
	mov dx, word ptr _gfx_screen_height_pixels
	sub dx, 4
	mov ax, 8
	int 33h
	xor cx, cx
	mov dx, word ptr _gfx_screen_width_pixels
	sub dx, 4
	mov ax, 7
	int 33h
	xor cx, cx
	mov ax, 24h
	int 33h
	mov al, 2
	and ch, ch
	je L00BA
	mov al, ch
L00BA:
	mov byte ptr _mouse_driver_type, al
	push ax
	mov ax, word ptr _gfx_screen_height_pixels
	shr ax, 1
	mov word ptr _mouse_x_pixels, ax
	mov ax, word ptr _gfx_screen_width_pixels
	shr ax, 1
	mov word ptr _mouse_y_pixels, ax
	call near ptr _mouse_refresh_position
	pop ax
	mov word ptr _mouse_cursor_initialized, 1
	retf
_mouse_initialize_driver	endp

; Raises the cursor show level once, selects any pointer-region callback under the current
; coordinates, and redraws through the video hooks; it changes cursor presentation state only. The
; recorded static call path contains no S/R draw or SaveRec write.
_mouse_show_cursor	proc	far
	push di
	inc word ptr _mouse_show_call_count
	jne L00E4
	inc word ptr _mouse_show_call_count+2
L00E4:
	mov byte ptr _cursor_reshow_shift_state, 0
	mov al, byte ptr _cursor_show_level
	and al, al
	jne L0120
	mov cx, word ptr _mouse_x_pixels
	mov dx, word ptr _mouse_y_pixels
	push ds
	lds di, dword ptr _cursor_region_queue_pointer
	mov ax, 0FFFFh
	xor bh, bh
	call near ptr _hotbox_hit_and_callback
	pop ds
	mov bx, di
	je L010C
	xor bx, bx
L010C:
	mov word ptr _cursor_current_hotbox_offset, bx
	mov al, 1
	pushf
	call near ptr _mouse_cursor_action
	inc byte ptr _cursor_show_level
	popf
	mov byte ptr _cursor_drawn_flag, 0
L0120:
	pop di
	retf
_mouse_show_cursor	endp

; redraw the mouse cursor through the display driver (AL = 1 show / 2 hide)
_mouse_cursor_action	proc	near
	inc byte ptr _cursor_update_lock
	push di
	lea di, _clip_active_list_offset
	push word ptr [di]
	push word ptr [di+2]
	push word ptr _gfx_clip_left_pixels
	push word ptr _gfx_clip_right_pixels
	mov cx, DGROUP
	mov word ptr [di+2], cx
	mov cx, offset DGROUP:_gfx_screen_clip_list
	mov word ptr [di], cx
	push word ptr _gfx_raster_operation
	push word ptr _gfx_fill_pattern
	push word ptr _gfx_background_colour
	push word ptr __foreColor
	push ax
	call dword ptr _gfx_set_copy_hook
	pop ax
	mov bx, word ptr _cursor_current_hotbox_offset
	and bx, bx
	jne L0169
	push ax
	call far ptr _mouse_default_cursor_action
	jmp short L0173
L0169:
	mov dx, seg _input_cursor_regions
	mov es, dx
	push ax
	call dword ptr es:[bx+8]
L0173:
	pop ax
	call dword ptr _gfx_set_attributes_hook
	add sp, 6
	call dword ptr _gfx_set_raster_op_hook
	pop ax
	pop word ptr _gfx_clip_right_pixels
	pop word ptr _gfx_clip_left_pixels
	pop word ptr _clip_active_list_segment
	pop word ptr _clip_active_list_offset
	pop di
	dec byte ptr _cursor_update_lock
	retn
_mouse_cursor_action	endp

; Lowers the pointer show level and restores the pixels under the drawn cursor on the
; visible-to-hidden transition; underflow is fatal. The recorded static call path contains no S/R
; draw or SaveRec write.
_mouse_hide_cursor	proc	far
	mov al, 1
	mov byte ptr _cursor_reshow_shift_state, al
	test byte ptr _cursor_show_level, 0FFh
	je L01CA
	jg L01B3
	push ds
	mov ax, offset DGROUP:_cursor_hide_underflow_message
	push ax
	call far ptr _puts
	call far ptr _Punt
L01B3:
	inc word ptr _mouse_hide_transition_count
	jne L01BD
	inc word ptr _mouse_hide_transition_count+2
L01BD:
	pushf
	cli
	mov ax, 2
	call near ptr _mouse_cursor_action
	dec byte ptr _cursor_show_level
	popf
L01CA:
	retf
_mouse_hide_cursor	endp

; Locks cursor drawing and hides the pointer before a caller accesses screen pixels. The recorded
; static call path contains no S/R draw or SaveRec write.
_mouse_begin_screen_access	proc	far
	inc byte ptr _gfx_cursor_draw_lock
	call far ptr _mouse_hide_cursor
	retf
_mouse_begin_screen_access	endp

; Releases the screen-access cursor lock and redraws the pointer when the outermost access ends.
; The recorded static call path contains no S/R draw or SaveRec write.
_mouse_end_screen_access	proc	far
	dec byte ptr _gfx_cursor_draw_lock
	jne L01E0
	call far ptr _mouse_show_cursor
L01E0:
	retf
_mouse_end_screen_access	endp

; Stores the far pointers for the cursor image and mask, reads their width and height words, and
; marks the cursor for redraw after driver initialization. The recorded static call path contains
; no S/R draw or SaveRec write.
_mouse_set_cursor_bitmaps	proc	far
	push bp
	mov bp, sp
	pushf
	cli
	les bx, dword ptr [bp+0Ah]
	mov word ptr _cursor_putimg_bitmap_pointer, bx
	mov word ptr _cursor_putimg_bitmap_pointer+2, es
	mov ax, word ptr es:[bx]
	mov word ptr _cursor_bitmap_width, ax
	mov ax, word ptr es:[bx+2]
	mov word ptr _cursor_bitmap_height, ax
	les bx, dword ptr [bp+6]
	mov word ptr _cursor_putpic_bitmap_pointer, bx
	mov word ptr _cursor_putpic_bitmap_pointer+2, es
	mov ax, word ptr _mouse_cursor_initialized
	and ax, ax
	je L0215
	mov byte ptr _cursor_drawn_flag, 1
L0215:
	popf
	pop bp
	retf
_mouse_set_cursor_bitmaps	endp

; Passes the requested horizontal and vertical mickey-to-pointer ratios to INT 33h function 0Fh.
; The recorded static call path contains no S/R draw or SaveRec write.
_mouse_set_mickey_ratio	proc	far
	push bp
	mov bp, sp
	mov cx, word ptr [bp+6]
	mov dx, word ptr [bp+8]
	mov ax, 0Fh
	int 33h
	pop bp
	retf
_mouse_set_mickey_ratio	endp

; Passes the requested double-speed threshold to the mouse driver with INT 33h function 13h. The
; recorded static call path contains no S/R draw or SaveRec write.
_mouse_set_double_speed	proc	far
	push bp
	mov bp, sp
	mov dx, word ptr [bp+6]
	mov ax, 13h
	int 33h
	pop bp
	retf
_mouse_set_double_speed	endp

; install the event handler (INT 33h/0Ch) and the INT 15h, INT 09h and INT 08h handlers
_input_install_hooks	proc	far
	xor ax, ax
	mov es, ax
	mov al, byte ptr es:[417h]
	and al, 20h
	mov byte ptr _kbd_saved_bios_bit_20, al
	mov ax, 1Ch
	mov bx, 2
	int 33h
	mov ax, 0Ch
	mov cx, 7Fh
	push cs
	pop es
	lea dx, _mouse_mickey_callback
	int 33h
	push ds
	push cs
	pop ds
	mov ax, 3515h
	int 21h
	mov word ptr cs:old_int15, bx
	mov word ptr cs:old_int15+2, es
	mov ax, 2515h
	lea dx, _kbd_int15_scan_hook
	int 21h
	mov ax, 3509h
	int 21h
	mov word ptr cs:old_int09, bx
	mov word ptr cs:old_int09+2, es
	mov ax, 2509h
	lea dx, _kbd_int09_hook
	int 21h
	mov ax, 3508h
	int 21h
	mov word ptr cs:old_int08, bx
	mov word ptr cs:old_int08+2, es
	mov ax, 2508h
	lea dx, _timer_input_interrupt
	int 21h
	pop ds
	inc byte ptr _input_hook_install_depth
	retf
_input_install_hooks	endp

; restore the INT 15h/09h/08h vectors and remove the mouse event handler
_input_remove_hooks	proc	far
	xor ax, ax
	mov es, ax
	mov al, byte ptr es:[417h]
	and al, 0DFh
	or al, byte ptr _kbd_saved_bios_bit_20
	mov byte ptr es:[417h], al
	cmp byte ptr _input_hook_install_depth, 0
	je L0301
	dec byte ptr _input_hook_install_depth
	push ds
	mov dx, word ptr cs:old_int15
	mov ds, word ptr cs:old_int15+2
	mov ax, ds
	or ax, dx
	je L02DC
	mov ax, 2515h
	int 21h
L02DC:
	mov dx, word ptr cs:old_int09
	mov ds, word ptr cs:old_int09+2
	mov ax, ds
	or ax, dx
	je L02F1
	mov ax, 2509h
	int 21h
L02F1:
	mov ax, 2508h
	mov dx, word ptr cs:old_int08
	mov ds, word ptr cs:old_int08+2
	int 21h
	pop ds
L0301:
	mov ax, 0Ch
	xor cx, cx
	int 33h
	mov word ptr _mouse_cursor_initialized, 0
	retf
_input_remove_hooks	endp

; Builds an input record from the supplied event arguments and enqueues it in the DOS input ring.
; The recorded static call path contains no S/R draw or SaveRec write.
_input_enqueue_event_args	proc	far
	push bp
	mov bp, sp
	mov es, word ptr [bp+8]
	mov bx, word ptr [bp+6]
	mov ax, word ptr [bp+0Ah]
	mov cx, word ptr [bp+0Ch]
	mov dx, word ptr [bp+0Eh]
	call far ptr _input_enqueue_event
	xor ax, ax
	pop bp
	retf
_input_enqueue_event_args	endp

; Returns the number of queued 16-byte input records in the DOS event ring. The recorded static
; call path contains no S/R draw or SaveRec write.
_input_event_count	proc	far
	mov ax, word ptr _input_event_ring_state
	retf
_input_event_count	endp

; dequeue one 16-byte input event into *dest; returns the remaining count
_input_pop_event	proc	far
	push bp
	mov bp, sp
	push si
	push di
	mov ax, word ptr _input_event_ring_state
	dec ax
	js L036A
	mov word ptr _input_event_ring_state, ax
	mov bx, word ptr _input_event_read_index
	mov si, bx
	inc bx
	cmp word ptr _input_event_ring_modulus, bx
	jg L034B
	xor bx, bx
L034B:
	pushf
	cli
	mov word ptr _input_event_read_index, bx
	mov bx, si
	mov si, word ptr _input_event_buffer_offset
	shl bx, 1
	shl bx, 1
	shl bx, 1
	shl bx, 1
	add si, bx
	les di, dword ptr [bp+6]
	mov cx, 8
	rep movsw
	popf
L036A:
	pop di
	pop si
	pop bp
	retf
_input_pop_event	endp

; enqueue an input event (AX, CX, DX, ES:BX) with shift state and BIOS tick time
_input_enqueue_event	proc	far
	pushf
	cli
	push ds
	push si
	push bx
	mov bx, DGROUP
	mov ds, bx
	mov bx, word ptr _input_event_write_index
	mov si, bx
	inc bx
	cmp word ptr _input_event_ring_modulus, bx
	jg L0387
	xor bx, bx
L0387:
	cmp word ptr _input_event_read_index, bx
	je L03E7
	mov word ptr _input_event_write_index, bx
	mov bx, si
	inc word ptr _input_event_ring_state
	mov si, word ptr _input_event_buffer_offset
	shl bx, 1
	shl bx, 1
	shl bx, 1
	shl bx, 1
	add si, bx
	pop bx
	mov word ptr [si+6], ax
	mov word ptr [si+8], cx
	mov word ptr [si+0Ah], dx
	mov word ptr [si+0Ch], bx
	mov word ptr [si+0Eh], es
	push ax
	push es
	mov ax, 40h
	mov es, ax
	mov ax, word ptr es:[17h]
	mov bx, word ptr es:[6Ch]
	pop es
	test byte ptr cs:shift_state, 80h
	je L03D1
	or ax, 1
L03D1:
	mov word ptr [si+2], ax
	mov word ptr [si+4], bx
	pop ax
	test ah, 0Ah
	je L03E3
	and byte ptr cs:shift_state, 7Fh
L03E3:
	pop si
	pop ds
	popf
	retf
L03E7:
	pop bx
	pop si
	pop ds
	popf
	retf
L03EC:
	popf
	retf
_input_enqueue_event	endp

; INT 33h user event handler (mickey mode converts relative motion); falls into 0445
_mouse_mickey_callback	proc	far
	test byte ptr cs:mickey_mode, 0FFh
	je _mouse_event_callback
	push ds
	push ax
	push si
	push di
	mov ax, DGROUP
	mov ds, ax
	mov cx, word ptr _mouse_x_pixels
	mov dx, word ptr _mouse_y_pixels
	sar si, 1
	sar di, 1
	mov ax, si
	sub ax, word ptr _mouse_last_half_mickeys_x
	mov word ptr _mouse_last_half_mickeys_x, si
	add cx, ax
	jns L041B
	xor cx, cx
L041B:
	cmp cx, word ptr _gfx_screen_width_pixels
	jl L0426
	mov cx, word ptr _gfx_screen_width_pixels
	dec cx
L0426:
	mov ax, di
	sub ax, word ptr _mouse_last_half_mickeys_y
	mov word ptr _mouse_last_half_mickeys_y, di
	add dx, ax
	jns L0436
	xor dx, bx
L0436:
	cmp dx, word ptr _gfx_screen_height_pixels
	jl L0441
	mov dx, word ptr _gfx_screen_height_pixels
	dec dx
L0441:
	pop di
	pop si
	pop ax
	pop ds
_mouse_mickey_callback	endp

; mouse event: update the button/position state, hot-box tracking and the cursor
_mouse_event_callback	proc	far
	pushf
	cli
	test byte ptr cs:mouse_busy, 0FFh
	jne L03EC
	inc byte ptr cs:mouse_busy
	popf
	push si
	push di
	push ds
	mov ah, al
	mov al, bl
	mov bx, DGROUP
	mov ds, bx
	mov word ptr _mouse_button_state, ax
	mov word ptr _mouse_x_pixels, cx
	mov word ptr _mouse_y_pixels, dx
	mov word ptr _mouse_callback_saved_ss, ss
	mov word ptr _mouse_callback_saved_sp, sp
	mov ss, bx
	mov sp, offset DGROUP:_mouse_callback_stack_top
	cld
	mov al, byte ptr _cursor_show_level
	and al, al
	jg L0488
L0481:
	mov al, 1
	mov byte ptr _cursor_drawn_flag, al
	jmp short L049D
L0488:
	mov al, byte ptr _gfx_cursor_draw_lock
	or al, byte ptr cs:timer_busy
	or al, byte ptr _cursor_update_lock
	jne L0481
	push es
	call far ptr _mouse_refresh_cursor
	pop es
L049D:
	mov ax, word ptr _mouse_button_state
	test byte ptr _mouse_event_callback_mask, ah
	je L04AA
	call word ptr _mouse_event_near_callback
L04AA:
	mov ss, word ptr _mouse_callback_saved_ss
	mov sp, word ptr _mouse_callback_saved_sp
	pop ds
	pop di
	pop si
	dec byte ptr cs:mouse_busy
	retf
_mouse_event_callback	endp

; Restores the prior cursor, dispatches the pointer?s current cursor-region callbacks, then marks
; the cursor for redraw. The recorded static call path contains no S/R draw or SaveRec write.
_mouse_refresh_cursor	proc	far
	push di
	inc word ptr _mouse_refresh_call_count
	jne L04C6
	inc word ptr _mouse_refresh_call_count+2
L04C6:
	test byte ptr _cursor_show_level, 0FFh
	jle L0502
	mov bx, word ptr _cursor_current_hotbox_offset
	mov al, 2
	call near ptr _mouse_cursor_action
	push ds
	push es
	mov ax, word ptr _mouse_button_state
	mov cx, word ptr _mouse_x_pixels
	mov dx, word ptr _mouse_y_pixels
	lds di, dword ptr _cursor_region_queue_pointer
	xor bh, bh
	call near ptr _hotbox_hit_and_callback
	pop ds
	pop es
	mov bx, di
	je L04F4
	xor bx, bx
L04F4:
	mov word ptr _cursor_current_hotbox_offset, bx
	mov al, 1
	call near ptr _mouse_cursor_action
	mov byte ptr _cursor_drawn_flag, 0
L0502:
	pop di
	retf
_mouse_refresh_cursor	endp

; long TickCount(void): timer ticks counted by the INT 08h handler
_TickCount	proc	far
	mov ax, word ptr cs:tick_count
	mov dx, word ptr cs:tick_count+2
	retf
_TickCount	endp

; Returns immediately; this compatibility hook has no DOS state or game effect. The recorded
; static call path contains no S/R draw or SaveRec write.
_input_noop_050e	proc	far
	retf
_input_noop_050e	endp

; Returns immediately; this compatibility entry has an empty DOS body. The recorded static call
; path contains no S/R draw or SaveRec write.
_input_noop_050f	proc	far
	retf
_input_noop_050f	endp

; Returns immediately; this compatibility hook has no DOS state or game effect. The recorded
; static call path contains no S/R draw or SaveRec write.
_input_noop_0510	proc	far
	retf
_input_noop_0510	endp

; Disables the software TickCount increment performed by the INT 08h handler. The recorded static
; call path contains no S/R draw or SaveRec write.
_timer_disable_tick_count	proc	far
	mov byte ptr cs:tick_count_on, 0
	retf
_timer_disable_tick_count	endp

; Enables the software TickCount increment performed by the INT 08h handler. The recorded static
; call path contains no S/R draw or SaveRec write.
_timer_enable_tick_count	proc	far
	mov byte ptr cs:tick_count_on, 1
	retf
_timer_enable_tick_count	endp

; INT 08h handler: tick counter, cursor keys repeat and cursor movement, chains to the old vector
_timer_input_interrupt	proc	far
	sub word ptr cs:tmr_countdown, 5
	jae L052E
	mov word ptr cs:tmr_countdown, 0
L052E:
	cld
	test byte ptr cs:tick_count_on, 1
	je L0543
	inc word ptr cs:tick_count
	jne L0543
	inc word ptr cs:tick_count+2
L0543:
	inc word ptr cs:tick_phase
	inc byte ptr cs:timer_busy
	cmp byte ptr cs:timer_busy, 1
	je L0558
	jmp near ptr L064A
L0558:
	push bx
	push ds
	mov bx, DGROUP
	mov ds, bx
	mov word ptr _input_timer_saved_ss, ss
	mov word ptr _input_timer_saved_sp, sp
	mov ss, bx
	mov sp, offset DGROUP:_input_timer_stack_top
	pushf
	sti
	push ax
	push es
	push cx
	push dx
	test byte ptr cs:mouse_busy, 0FFh
	je L057D
	jmp near ptr L063B
L057D:
	test byte ptr _cursor_show_level, 0FFh
	jle L059F
	test byte ptr _gfx_cursor_draw_lock, 0FFh
	jne L05CB
	test byte ptr _cursor_update_lock, 0FFh
	jne L05CB
	shr byte ptr _cursor_drawn_flag, 1
	jae L05CB
	call far ptr _mouse_refresh_cursor
	jmp short L05CB
L059F:
	shr byte ptr _cursor_reshow_shift_state, 1
	jne L05CB
	mov byte ptr _cursor_reshow_shift_state, 1
	test byte ptr _cursor_drawn_flag, 0FFh
	jne L05B8
	test byte ptr _kbd_pointer_suppressed, 0FFh
	jne L05CB
L05B8:
	test byte ptr _gfx_cursor_draw_lock, 0FFh
	jne L05CB
	test byte ptr _cursor_update_lock, 0FFh
	jne L05CB
	call far ptr _mouse_show_cursor
L05CB:
	mov bl, byte ptr _kbd_pointer_dx
	add bl, byte ptr _kbd_pointer_dx_bias
	mov bh, byte ptr _kbd_pointer_dy
	add bh, byte ptr _kbd_pointer_dy_bias
	and bx, bx
	je L063B
	jb L0600
	mov ax, word ptr cs:tick_phase
	cmp ax, 4
	je L05F4
	cmp ax, 0Ah
	je L05F4
	cmp ax, 1Ch
	jne L05F8
L05F4:
	inc byte ptr _kbd_pointer_accel_shift
L05F8:
	mov cl, byte ptr _kbd_pointer_accel_shift
	shl bh, cl
	shl bl, cl
L0600:
	mov al, bl
	cbw
	add ax, word ptr _mouse_x_pixels
	cmp ax, 0
	jge L060E
	xor ax, ax
L060E:
	mov cx, word ptr _gfx_screen_width_pixels
	cmp ax, cx
	jl L0619
	mov ax, cx
	dec ax
L0619:
	mov word ptr _mouse_x_pixels, ax
	mov al, bh
	cbw
	add ax, word ptr _mouse_y_pixels
	cmp ax, 0
	jge L062A
	xor ax, ax
L062A:
	mov cx, word ptr _gfx_screen_height_pixels
	cmp ax, cx
	jl L0635
	mov ax, cx
	dec ax
L0635:
	mov word ptr _mouse_y_pixels, ax
	call near ptr _mouse_refresh_position
L063B:
	pop dx
	pop cx
	pop es
	pop ax
	popf
	mov ss, word ptr _input_timer_saved_ss
	mov sp, word ptr _input_timer_saved_sp
	pop ds
	pop bx
L064A:
	dec byte ptr cs:timer_busy
	jmp dword ptr cs:old_int08
L0654:
	popf
L0655:
	jmp dword ptr cs:old_int15
_timer_input_interrupt	endp

; INT 15h handler: AH=4Fh keyboard intercept feeds the scan code processor
_kbd_int15_scan_hook	proc	far
	jae L0655
	pushf
	cmp ah, 4Fh
	jne L0654
	cli
	test byte ptr cs:kbd_hook_on, 0FFh
	je L0654
	test byte ptr cs:kbd_busy, 0FFh
	jne L0654
	inc byte ptr cs:kbd_busy
	popf
	push ax
	push dx
	push ds
	pushf
	cld
	mov dx, DGROUP
	mov ds, dx
	mov word ptr _input_callback_saved_ss, ss
	mov word ptr _input_callback_saved_sp, sp
	mov ss, dx
	mov sp, offset DGROUP:_kbd_scan_hook_stack_top
	mov dl, byte ptr _kbd_int09_seen_flag
	xor dl, dl
	jne L06B1
	call near ptr _kbd_process_scan
L069B:
	mov ss, word ptr _input_callback_saved_ss
	mov sp, word ptr _input_callback_saved_sp
	pop ax
	pop ds
	pop dx
	pop ax
	dec byte ptr cs:kbd_busy
	jmp dword ptr cs:old_int15
L06B1:
	push es
	xor dx, dx
	mov byte ptr _kbd_int09_seen_flag, dl
	mov es, dx
	mov dx, word ptr cs:old_int09
	mov word ptr es:[24h], dx
	mov dx, word ptr cs:old_int09+2
	mov word ptr es:[26h], dx
	xor dx, dx
	mov word ptr cs:old_int09+2, dx
	mov word ptr cs:old_int09, dx
	pop es
	jmp L069B
L06DD:
	popf
	jmp dword ptr cs:old_int09
_kbd_int15_scan_hook	endp

; INT 09h handler: reads port 60h and feeds the scan code processor, then chains
_kbd_int09_hook	proc	far
	pushf
	cli
	test byte ptr cs:kbd_hook_on, 0FFh
	je L06DD
	test byte ptr cs:kbd_busy, 0FFh
	jne L06DD
	inc byte ptr cs:kbd_busy
	popf
	push ax
	cld
	in al, 60h
	mov ah, al
	push dx
	push ds
	mov dx, DGROUP
	mov ds, dx
	mov word ptr _input_callback_saved_ss, ss
	mov word ptr _input_callback_saved_sp, sp
	mov ss, dx
	mov sp, offset DGROUP:_kbd_scan_hook_stack_top
	mov byte ptr _kbd_int09_seen_flag, 1
	call near ptr _kbd_process_scan
	mov ss, word ptr _input_callback_saved_ss
	mov sp, word ptr _input_callback_saved_sp
	pop ds
	pop dx
	cli
	pushf
	call dword ptr cs:old_int09
	jb L073F
	push es
	mov ax, 40h
	mov es, ax
	mov ax, word ptr es:[1Ah]
	mov word ptr es:[1Ch], ax
	pop es
L073F:
	pop ax
	dec byte ptr cs:kbd_busy
	iret
_kbd_int09_hook	endp

kbd_last_scan	db	0		; previous scan code (E0h prefix test)


; scan code processor: shift/E0 tracking, key state table, key events, cursor-key mouse emulation
_kbd_process_scan	proc	near
	push es
	push di
	push bx
	push cx
	push si
	push ax
	mov bx, ds
	mov es, bx
	mov ah, al
	and al, 7Fh
	xor ah, al
	mov bl, al
	xor bh, bh
	cmp byte ptr cs:kbd_last_scan, 0E0h
	je L07A1
	mov cl, 2
	cmp al, 2Ah
	je L076F
	cmp al, 36h
	jne L07A1
	shr cl, 1
L076F:
	push bx
	xor bx, bx
	mov es, bx
	pop bx
	and ah, ah
	jns L0782
	not cl
	and byte ptr cs:shift_state, cl
	jmp short L0787
L0782:
	or byte ptr cs:shift_state, cl
L0787:
	and byte ptr cs:shift_state, 3
	mov cl, byte ptr cs:shift_state
	cmp cl, byte ptr cs:last_shift
	je L079E
	mov byte ptr cs:last_shift, cl
L079E:
	jmp L07F7
L07A1:
	cmp byte ptr [bx+_kbd_scan_code_state], ah
	je L07F8
	mov byte ptr [bx+_kbd_scan_code_state], ah
	rol ah, 1
	jb L07C0
	push es
	push ax
	mov bh, 0FAh
	mov bl, al
	xor ax, ax
	mov es, ax
	call far ptr _input_enqueue_event
	pop ax
	pop es
L07C0:
	xor ah, 1
	mov cx, 13h
	mov di, offset DGROUP:_kbd_keypad_scan_codes
	mov bx, di
	repne scasb
	stc
	jcxz L07F8
	xor cx, cx
	mov es, cx
	sub di, bx
	mov bx, di
	mov cl, byte ptr es:[417h]
	cmp bx, 4
	jg L07ED
	test cl, 0Ch
	je L07ED
	test ah, 1
	stc
	jne L07F8
L07ED:
	shl bx, 1
	jmp word ptr [bx+_kbd_keypad_handler_table-2]
L07F3:
	stc
	cmc
	jmp short L07F8
L07F7:
	stc
L07F8:
	pop ax
	pop si
	pop cx
	pop bx
	pop di
	pop es
	mov byte ptr cs:kbd_last_scan, al
	retn
L0803:
	test cl, 0Fh
	je L0811
	xor ah, ah
	mov byte ptr cs:shift_state, ah
	jmp short L0818
L0811:
	ror ah, 1
	xor byte ptr cs:shift_state, ah
L0818:
	call near ptr _mouse_refresh_position
	jmp L07F7
	mov al, 10h
	jmp short L088A
L0821:
	test cl, 4
	je L07F7
	test cl, 0Bh
	jne L07F7
	test ah, 1
	je L07F7
	mov al, 1
	jmp short L088A
L0834:
	test cl, 0Bh
	jne L07F7
	test ah, 1
	je L07F7
	test cl, 4
	je L0847
	mov al, 2
	jmp short L088A
L0847:
	mov al, 6
	jmp short L088A
L084B:
	test ah, 1
	je L07F7
	test cl, 0Bh
	jne L07F7
	test cl, 4
	je L085E
	mov al, 3
	jmp short L088A
L085E:
	mov al, 7
	jmp short L088A
L0862:
	test cl, 4
	je L07F7
	test cl, 0Bh
	jne L07F7
	test ah, 1
	je L07F7
	mov al, 4
	jmp short L088A
L0875:
	jmp L07F7
L0877:
	test cl, 4
	je L0875
	test cl, 0Bh
	jne L0875
	test ah, 1
	je L0875
	mov al, 5
	jmp short L088A
L088A:
	ror ah, 1
	or al, ah
	mov bh, 0F0h
	mov bl, al
	call far ptr _input_enqueue_event
	jmp L07F7
	mov bh, 0FAh
	ror ah, 1
	or al, ah
	mov bl, al
	call far ptr _input_enqueue_event
	jmp L07F7
	nop
L08AB:
	and ah, ah
	je L08D3
	mov bx, word ptr _gfx_screen_height_pixels
	mov cl, 7
	shr bx, cl
	inc bx
	neg bl
	mov bh, bl
	xor bl, bl
	jmp short L0915
L08C0:
	and ah, ah
	je L08D3
	mov bx, word ptr _gfx_screen_height_pixels
	mov cl, 7
	shr bx, cl
	inc bx
	mov bh, bl
	xor bl, bl
	jmp short L0915
L08D3:
	mov byte ptr _kbd_pointer_dy, ah
	jmp short L0929
L08D9:
	mov byte ptr _kbd_pointer_dx, ah
	jmp short L0929
L08DF:
	and ah, ah
	je L08D9
	mov bx, word ptr _gfx_screen_width_pixels
	shr bx, 1
	shr bx, 1
	shr bx, 1
	shr bx, 1
	shr bx, 1
	shr bx, 1
	shr bx, 1
	or bx, 1
	jmp short L0915
L08FA:
	and ah, ah
	je L08D9
	mov bx, word ptr _gfx_screen_width_pixels
	shr bx, 1
	shr bx, 1
	shr bx, 1
	shr bx, 1
	shr bx, 1
	shr bx, 1
	shr bx, 1
	or bx, 1
	neg bl
L0915:
	mov al, bl
	and al, al
	je L091F
	cbw
	mov byte ptr _kbd_pointer_dx, al
L091F:
	mov al, bh
	and al, al
	je L0929
	cbw
	mov byte ptr _kbd_pointer_dy, al
L0929:
	call near ptr L09D9
	jmp L07F3
L092F:
	mov bx, word ptr _gfx_screen_height_pixels
	shr bx, 1
	mov word ptr _mouse_y_pixels, bx
	mov bx, word ptr _gfx_screen_width_pixels
	shr bx, 1
	mov word ptr _mouse_x_pixels, bx
	jmp near ptr L09E3
L0946:
	and ah, ah
	je L09AC
	xor ax, ax
	mov bx, word ptr _mouse_x_pixels
	cmp bx, 8
	jbe L0958
	mov ax, 6
L0958:
	mov word ptr _mouse_x_pixels, ax
	jmp near ptr L09E3
L095E:
	and ah, ah
	je L09AC
	mov ax, word ptr _gfx_screen_width_pixels
	dec ax
	mov bx, ax
	sub bx, 8
	cmp bx, word ptr _mouse_x_pixels
	jb L0974
	sub ax, 6
L0974:
	mov word ptr _mouse_x_pixels, ax
	jmp short L09E3
L0979:
	and ah, ah
	je L09AC
	xor ax, ax
	mov bx, word ptr _mouse_y_pixels
	cmp bx, 8
	jbe L098B
	mov ax, 6
L098B:
	mov word ptr _mouse_y_pixels, ax
	jmp short L09E3
L0990:
	and ah, ah
	je L09AC
	mov ax, word ptr _gfx_screen_height_pixels
	dec ax
	mov bx, ax
	sub bx, 8
	cmp bx, word ptr _mouse_y_pixels
	jbe L09A6
	sub ax, 6
L09A6:
	mov word ptr _mouse_y_pixels, ax
	call near ptr _mouse_refresh_position
L09AC:
	jmp L07F3
L09AF:
	mov al, byte ptr _mouse_button_state
	and al, 0FEh
	or al, ah
	shl ah, 1
	mov bl, al
	and ah, ah
	jne _kbd_dispatch_pointer_action
	mov ah, 4
	jmp short _kbd_dispatch_pointer_action
L09C2:
	mov al, byte ptr _mouse_button_state
	and al, 0FDh
	shl ah, 1
	or al, ah
	shl ah, 1
	shl ah, 1
	mov bl, al
	and ah, ah
	jne _kbd_dispatch_pointer_action
	mov ah, 10h
	jmp short _kbd_dispatch_pointer_action
L09D9:
	xor ax, ax
	mov word ptr cs:tick_phase, ax
	mov byte ptr _kbd_pointer_accel_shift, al
	retn
L09E3:
	call near ptr _mouse_refresh_position
	jmp L07F3
_kbd_process_scan	endp

; Applies the requested screen coordinates through the mouse-driver position path and refreshes
; the stored pointer position. The recorded static call path contains no S/R draw or SaveRec
; write.
_mouse_set_position	proc	far
	push bp
	mov bp, sp
	mov cx, word ptr [bp+6]
	mov dx, word ptr [bp+8]
	call near ptr _mouse_update_position_regs
	pop bp
	retf
_mouse_set_position	endp

; Feeds the stored pointer coordinates back through the mouse position-update path. The recorded
; static call path contains no S/R draw or SaveRec write.
_mouse_refresh_position	proc	near
	mov cx, word ptr _mouse_x_pixels
	mov dx, word ptr _mouse_y_pixels
_mouse_refresh_position	endp

; Refreshes the hardware mouse-button state when applicable, then dispatches the current pointer
; event. The recorded static call path contains no S/R draw or SaveRec write.
_mouse_update_position_regs	proc	near
	mov bl, byte ptr _mouse_button_state
	mov al, 1
	mov ah, byte ptr _mouse_driver_type
	and ah, ah
	je L0A16
	push ax
	push bx
	mov ax, 4
	int 33h
	pop bx
	pop ax
L0A16:
	push cs
	call near ptr _mouse_event_callback
	retn
_mouse_update_position_regs	endp

; Dispatches a keyboard-generated pointer action using the current stored pointer coordinates. The
; recorded static call path contains no S/R draw or SaveRec write.
_kbd_dispatch_pointer_action	proc	near
	call near ptr L0A21
	jmp L07F3
L0A21:
	mov al, ah
	mov cx, word ptr _mouse_x_pixels
	mov dx, word ptr _mouse_y_pixels
	push cs
	call near ptr _mouse_event_callback
	retn
_kbd_dispatch_pointer_action	endp

; Returns the selected scan-code state byte with its high-bit encoding normalized. The recorded
; static call path contains no S/R draw or SaveRec write.
_kbd_scan_state	proc	far
	push bp
	mov bp, sp
	mov bx, word ptr [bp+6]
	mov al, byte ptr [bx+_kbd_scan_code_state]
	xor al, 80h
	xor ah, ah
	pop bp
	retf
_kbd_scan_state	endp

; Disables keyboard-driven pointer emulation, clears pointer-step biases and shift state, and
; refreshes the hardware mouse-button state. The recorded static call path contains no S/R draw or
; SaveRec write.
_kbd_disable_mouse_emulation	proc	far
	call far ptr _kbd_enable_mouse_emulation
	xor bx, bx
	mov byte ptr cs:kbd_hook_on, bl
	mov byte ptr _kbd_clear_numlock_on_poll, bl
	mov ax, 3
	int 33h
	mov word ptr _mouse_button_state, bx
	xor al, al
	mov byte ptr cs:shift_state, al
	mov byte ptr _kbd_pointer_dx, al
	mov byte ptr _kbd_pointer_dy, al
	mov byte ptr _kbd_pointer_dx_bias, al
	mov byte ptr _kbd_pointer_dy_bias, al
	retf
_kbd_disable_mouse_emulation	endp

; Clears the scan-code state table and enables keyboard scan processing; the next BIOS-key poll
; also clears Num Lock. The recorded static call path contains no S/R draw or SaveRec write.
_kbd_enable_mouse_emulation	proc	far
	push di
	mov ax, ds
	mov es, ax
	mov di, offset DGROUP:_kbd_scan_code_state
	mov ax, 8080h
	mov cx, 40h
	rep stosw
	mov byte ptr cs:kbd_hook_on, 1
	mov byte ptr _kbd_clear_numlock_on_poll, 1
	pop di
	retf
_kbd_enable_mouse_emulation	endp

; Searches a hot-box queue for the requested identifier and returns carry set when no record
; matches. The recorded static call path contains no S/R draw or SaveRec write.
_hotbox_find_id	proc	near
	mov cx, word ptr es:[di]
	add di, 2
	jmp short L0A9B
L0A91:
	cmp ax, word ptr es:[di+0Ch]
	je L0AA1
	dec cx
	add di, 12h
L0A9B:
	and cx, cx
	jne L0A91
	stc
	retn
L0AA1:
	clc
	retn
_hotbox_find_id	endp

; Clears the proximity and object-hit queues, resets the dispatch selector, and installs the near
; callback with event mask 1Fh. The recorded static call path contains no S/R draw or SaveRec
; write.
_hotbox_initialize_dispatch	proc	far
	les bx, dword ptr _input_hotbox_dispatch_table
	xor ax, ax
	mov word ptr es:[bx], ax
	les bx, dword ptr _input_hotbox_dispatch_table+6
	mov word ptr es:[bx], ax
	mov byte ptr _g_5FF8, al
	lea ax, _hotbox_dispatch_event
	mov word ptr _mouse_event_near_callback, ax
	mov al, 1Fh
	mov byte ptr _mouse_event_callback_mask, al
	retf
_hotbox_initialize_dispatch	endp

; Appends a 18-byte rectangle/callback record to a hot-box queue under interrupt exclusion; a full
; queue reports HotBox overflow through Punt. The recorded static call path contains no S/R draw
; or SaveRec write.
_hotbox_append	proc	far
	push bp
	mov bp, sp
	push si
	push di
	pushf
	push ds
	cli
	les di, dword ptr [bp+0Ah]
	mov bx, word ptr es:[di]
	cmp bx, word ptr es:[di-2]
	jge L0AF1
	inc word ptr es:[di]
	add di, 2
	mov al, 12h
	mul bl
	mov cx, 9
	add di, ax
	lds si, dword ptr [bp+6]
	rep movsw
	pop ds
	popf
	pop di
	pop si
	pop bp
	retf
L0AF1:
	popf
	mov ax, offset DGROUP:_input_hotbox_overflow_message
	push ax
	call far ptr _puts
	call far ptr _Punt
_hotbox_append	endp

; Inserts a rectangle/callback record at the head of a hot-box queue, shifting existing entries;
; cursor-region changes hide and redraw the cursor around the edit. The recorded static call path
; contains no S/R draw or SaveRec write.
_hotbox_prepend	proc	far
	push bp
	mov bp, sp
	push si
	push di
	push ds
	les di, dword ptr [bp+0Ah]
	cmp di, offset _input_cursor_regions
	jne L0B17
	call far ptr _mouse_hide_cursor
	les di, dword ptr [bp+0Ah]
L0B17:
	pushf
	cli
	mov bx, word ptr es:[di]
	cmp bx, word ptr es:[di-2]
	jge L0AF1
	inc word ptr es:[di]
	add di, 2
	push di
	and bx, bx
	je L0B46
	mov al, 12h
	mul bl
	mov cx, ax
	mov ax, es
	mov ds, ax
	add di, cx
	add di, 10h
	mov si, di
	sub si, 12h
	std
	shr cx, 1
	rep movsw
L0B46:
	cld
	lds si, dword ptr [bp+6]
	pop di
	mov cx, 9
	rep movsw
	popf
	pop ds
	call far ptr _mouse_show_cursor
	pop di
	pop si
	pop bp
	retf
_hotbox_prepend	endp

; Removes the first queue record with the requested identifier and compacts later records;
; cursor-region changes hide and redraw the cursor around the edit. The recorded static call path
; contains no S/R draw or SaveRec write.
_hotbox_remove_id	proc	far
	push bp
	mov bp, sp
	sub sp, 2
	push si
	push di
	push ds
	mov word ptr [bp-2], 0
	les di, dword ptr [bp+8]
	cmp di, offset _input_cursor_regions
	jne L0B84
	test byte ptr _cursor_show_level, 0FFh
	jle L0B84
	call far ptr _mouse_hide_cursor
	inc word ptr [bp-2]
	les di, dword ptr [bp+8]
L0B84:
	pushf
	cli
	mov ax, word ptr [bp+6]
	mov si, di
	call near ptr _hotbox_find_id
	jb L0BB0
	mov cx, es
	mov ds, cx
	dec word ptr [si]
	mov bx, word ptr [si]
	add si, 2
	mov al, 12h
	mul bl
	add ax, si
	sub ax, di
	je L0BB0
	mov cx, ax
	shr cx, 1
	mov si, di
	add si, 12h
	rep movsw
L0BB0:
	popf
	sti
	pop ds
	test word ptr [bp-2], 0FFh
	je L0BBF
	call far ptr _mouse_show_cursor
L0BBF:
	pop di
	pop si
	mov sp, bp
	pop bp
	retf
_hotbox_remove_id	endp

; Tests the current pointer against the rectangle stored for an identifier, with inclusive right
; and bottom edges. The recorded static call path contains no S/R draw or SaveRec write.
_hotbox_contains_pointer	proc	far
	push bp
	mov bp, sp
	push si
	push di
	push ds
	mov ax, word ptr [bp+6]
	les di, dword ptr [bp+8]
	call near ptr _hotbox_find_id
	jb L0BF8
	mov ax, 1
	mov bx, word ptr _mouse_x_pixels
	cmp bx, word ptr es:[di]
	jl L0BF8
	cmp bx, word ptr es:[di+4]
	jg L0BF8
	mov bx, word ptr _mouse_y_pixels
	cmp bx, word ptr es:[di+2]
	jl L0BF8
	cmp bx, word ptr es:[di+6]
	jle L0BFA
L0BF8:
	xor ax, ax
L0BFA:
	pop ds
	pop di
	pop si
	pop bp
	retf
_hotbox_contains_pointer	endp

; Returns the id of the first registered dispatch rectangle containing the pointer, or zero when
; none matches. The recorded static call path contains no S/R draw or SaveRec write.
_hotbox_pointer_hit_id	proc	far
	push si
	push di
	push ds
	les di, dword ptr _input_hotbox_dispatch_table+12
	mov cx, word ptr _mouse_x_pixels
	mov dx, word ptr _mouse_y_pixels
	mov bl, byte ptr es:[di]
	and bl, bl
	je L0C36
	add di, 2
L0C18:
	cmp cx, word ptr es:[di]
	jl L0C2F
	cmp cx, word ptr es:[di+4]
	jg L0C2F
	cmp dx, word ptr es:[di+2]
	jl L0C2F
	cmp dx, word ptr es:[di+6]
	jl L0C3A
L0C2F:
	add di, 12h
	dec bl
	jne L0C18
L0C36:
	xor ax, ax
	jmp short L0C3E
L0C3A:
	mov ax, word ptr es:[di+0Ch]
L0C3E:
	pop ds
	pop di
	pop si
	retf
_hotbox_pointer_hit_id	endp

; Copies the registered rectangle for an identifier to the caller and returns whether that id
; exists. The recorded static call path contains no S/R draw or SaveRec write.
_hotbox_get_rect	proc	far
	push bp
	mov bp, sp
	push si
	push di
	push ds
	mov ax, word ptr [bp+6]
	les di, dword ptr [bp+8]
	call near ptr _hotbox_find_id
	jb L0C79
	mov ax, word ptr es:[di]
	mov bx, word ptr es:[di+2]
	mov cx, word ptr es:[di+4]
	mov dx, word ptr es:[di+6]
	les di, dword ptr [bp+0Ch]
	mov word ptr es:[di], ax
	mov word ptr es:[di+2], bx
	mov word ptr es:[di+4], cx
	mov word ptr es:[di+6], dx
	mov ax, 1
	jmp short L0C7B
L0C79:
	xor ax, ax
L0C7B:
	pop ds
	pop di
	pop si
	pop bp
	retf
_hotbox_get_rect	endp

; Moves the mouse to the integer center of the registered dispatch rectangle for the requested id.
; The recorded static call path contains no S/R draw or SaveRec write.
_hotbox_center_pointer	proc	far
	push bp
	mov bp, sp
	push di
	push si
	mov ax, word ptr [bp+6]
	les di, dword ptr _input_hotbox_dispatch_table+12
	mov si, di
	call near ptr _hotbox_find_id
	jb L0CAF
	mov ax, word ptr es:[di+2]
	add ax, word ptr es:[di+6]
	shr ax, 1
	push ax
	mov bx, word ptr es:[di]
	add bx, word ptr es:[di+4]
	shr bx, 1
	push bx
	call far ptr _mouse_set_position
	pop bx
	pop bx
L0CAF:
	pop si
	pop di
	pop bp
	retf
_hotbox_center_pointer	endp

; Processes the active hot-box queues for the current mouse state and invokes the registered event
; callback when its mask admits the event. The recorded static call path contains no S/R draw or
; SaveRec write.
_hotbox_dispatch_event	proc	near
	push es
	push ds
	push si
	push di
	mov si, DGROUP
	mov es, si
	mov si, offset DGROUP:_input_hotbox_dispatch_table
	assume es:DGROUP
	mov ax, word ptr es:_mouse_button_state
	mov cx, word ptr es:_mouse_x_pixels
	mov dx, word ptr es:_mouse_y_pixels
	assume es:nothing
L0CCD:
	lds di, dword ptr es:[si]
	mov bx, word ptr es:[si+4]
	and bl, ah
	je L0CE1
	push es
	mov bh, bl
	call near ptr _hotbox_hit_and_callback
	pop es
	je L0CEA
L0CE1:
	add si, 6
	cmp word ptr es:[si], 0
	jne L0CCD
L0CEA:
	pop di
	pop si
	pop ds
	pop es
	retn
_hotbox_dispatch_event	endp

; Finds the first hot-box record containing the pointer, invokes its callback, and reports whether
; a hit occurred. The recorded static call path contains no S/R draw or SaveRec write.
_hotbox_hit_and_callback	proc	near
	mov bl, byte ptr [di]
	and bl, bl
	je L0D47
	add di, 2
L0CF8:
	test word ptr [di+10h], ax
	je L0D40
	cmp cx, word ptr [di]
	jl L0D40
	cmp cx, word ptr [di+4]
	jg L0D40
	cmp dx, word ptr [di+2]
	jl L0D40
	cmp dx, word ptr [di+6]
	jg L0D40
	and bh, bh
	je L0D49
	push ds
	push bx
	mov bx, ds
	mov es, bx
	push dx
	push cx
	push ax
	push word ptr [di+0Eh]
	push word ptr [di+0Ch]
	mov ax, DGROUP
	mov ds, ax
	call dword ptr es:[di+8]
	add sp, 0Ah
	and ax, ax
	mov ax, word ptr _mouse_button_state
	mov cx, word ptr _mouse_x_pixels
	mov dx, word ptr _mouse_y_pixels
	pop bx
	pop ds
	je L0D47
L0D40:
	add di, 12h
	dec bl
	jne L0CF8
L0D47:
	inc bl
L0D49:
	retn
_hotbox_hit_and_callback	endp

cursor_mode	db	0FFh		; current cursor mode (1 or 2)

	public	_mouse_default_cursor_thunk
; Provides the cursor-region callback entry used to select the built-in pointer image from the
; current mouse-button mode; it aliases the default cursor action. The recorded static call path
; contains no S/R draw or SaveRec write.
_mouse_default_cursor_thunk	label	far
	even
; Selects and switches the built-in pointer image from the low two mouse-button mode bits;
; restores the saved under-cursor picture when returning to the arrow. The recorded static call
; path contains no S/R draw or SaveRec write.
_mouse_default_cursor_action	proc	far
	push bp
	mov bp, sp
	mov ax, word ptr [bp+6]
	and al, 3
	jne L0D58
	jmp short L0D93
L0D58:
	cmp byte ptr cs:cursor_mode, al
	je L0D95
	mov byte ptr cs:cursor_mode, al
	dec al
	jne L0D6C
	call near ptr _mouse_draw_default_cursor
	jmp short L0D93
L0D6C:
	dec al
	jne L0D93
	push word ptr _gfx_saved_rect_transfer_active
	mov word ptr _gfx_saved_rect_transfer_active, 1
	push ds
	push word ptr _cursor_save_under_offset
	push word ptr _cursor_drawn_top
	push word ptr _cursor_drawn_left
	call far ptr _GPutPic
	add sp, 8
	pop word ptr _gfx_saved_rect_transfer_active
L0D93:
	pop bp
	retf
L0D95:
	push ds
	mov ax, offset DGROUP:_cursor_error_message
	push ax
	call far ptr _debug_message_noop
	add sp, 4
	jmp L0D93
_mouse_default_cursor_action	endp

; Chooses the default, alternate-region or custom cursor bitmap, captures the background under it,
; then paints its mask and image. The recorded static call path contains no S/R draw or SaveRec
; write.
_mouse_draw_default_cursor	proc	near
	les bx, dword ptr _cursor_putimg_bitmap_pointer
	mov word ptr _cursor_selected_putimg_pointer, bx
	mov word ptr _cursor_selected_putimg_pointer+2, es
	mov ax, word ptr es:[bx]
	mov word ptr _cursor_selected_width, ax
	mov ax, word ptr es:[bx+2]
	mov word ptr _cursor_selected_height, ax
	les bx, dword ptr _cursor_putpic_bitmap_pointer
	mov word ptr _cursor_selected_putpic_pointer, bx
	mov word ptr _cursor_selected_putpic_pointer+2, es
	les bx, dword ptr _cursor_alternate_mask_handle
	mov ax, es
	and ax, ax
	je L0E29
	mov ax, word ptr _cursor_current_hotbox_offset
	and ax, ax
	jne L0E29
	les bx, dword ptr es:[bx]
	test word ptr _cursor_alternate_rect_active, 0FFh
	je L0E29
	mov cx, word ptr _mouse_x_pixels
	mov dx, word ptr _mouse_y_pixels
	cmp cx, word ptr _cursor_alternate_rect_left
	jl L0E29
	cmp cx, word ptr _cursor_alternate_rect_right
	jg L0E29
	cmp dx, word ptr _cursor_alternate_rect_top
	jl L0E29
	cmp dx, word ptr _cursor_alternate_rect_bottom
	jg L0E29
	mov word ptr _cursor_selected_putimg_pointer, bx
	mov word ptr _cursor_selected_putimg_pointer+2, es
	mov ax, word ptr es:[bx]
	mov word ptr _cursor_selected_width, ax
	mov ax, word ptr es:[bx+2]
	mov word ptr _cursor_selected_height, ax
	les bx, dword ptr _cursor_alternate_image_handle
	les bx, dword ptr es:[bx]
	mov word ptr _cursor_selected_putpic_pointer, bx
	mov word ptr _cursor_selected_putpic_pointer+2, es
L0E29:
	test byte ptr cs:shift_state, 0FFh
	je L0E62
	les bx, dword ptr _cursor_custom_mask_handle
	mov ax, es
	and ax, ax
	je L0E62
	les bx, dword ptr es:[bx]
	mov word ptr _cursor_selected_putimg_pointer, bx
	mov word ptr _cursor_selected_putimg_pointer+2, es
	mov ax, word ptr es:[bx]
	mov word ptr _cursor_selected_width, ax
	mov ax, word ptr es:[bx+2]
	mov word ptr _cursor_selected_height, ax
	les bx, dword ptr _cursor_custom_image_handle
	les bx, dword ptr es:[bx]
	mov word ptr _cursor_selected_putpic_pointer, bx
	mov word ptr _cursor_selected_putpic_pointer+2, es
L0E62:
	push word ptr _gfx_saved_rect_transfer_active
	mov word ptr _gfx_saved_rect_transfer_active, 1
	push si
	push di
	mov di, word ptr _mouse_x_pixels
	push di
	and di, -8
	push ds
	push word ptr _cursor_save_under_offset
	mov si, word ptr _mouse_y_pixels
	mov word ptr _cursor_drawn_left, di
	mov word ptr _cursor_drawn_top, si
	mov ax, si
	mov bx, di
	add ax, word ptr _cursor_selected_height
	add bx, word ptr _cursor_selected_width
	add bx, 7
	mov word ptr _cursor_drawn_right, bx
	mov word ptr _cursor_drawn_bottom, ax
	push ax
	push bx
	push si
	push di
	call dword ptr _gfx_capture_rect_hook
	add sp, 0Ch
	pop di
	xor ax, ax
	push ax
	push ax
	mov ax, 0FF0Fh
	push ax
	call dword ptr _gfx_set_attributes_hook
	add sp, 6
	call dword ptr _gfx_set_and_hook
	xor ax, ax
	mov word ptr _gfx_saved_rect_transfer_active, ax
	les ax, dword ptr _cursor_selected_putimg_pointer
	push es
	push ax
	push si
	push di
	call far ptr _GPutImg
	add sp, 8
	call dword ptr _gfx_set_xor_hook
	les ax, dword ptr _cursor_selected_putpic_pointer
	push es
	push ax
	push si
	push di
	call far ptr _GPutPic
	add sp, 8
	pop di
	pop si
	pop word ptr _gfx_saved_rect_transfer_active
	xor ax, ax
	retn
_mouse_draw_default_cursor	endp

; Returns whether BIOS keyboard flag bit 10h (Scroll Lock) is set. The recorded static call path
; contains no S/R draw or SaveRec write.
_kbd_scroll_lock_state	proc	far
	xor ax, ax
	mov es, ax
	mov al, byte ptr es:[417h]
	xor ah, ah
	and ax, 10h
	retf
_kbd_scroll_lock_state	endp

MOUSE_TEXT	ends
	end
