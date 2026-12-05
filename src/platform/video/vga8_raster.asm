; Implements the screen and bitmap operations for the 256 colour display path. Its entries
; include raster operations and a driver dispatch table.
; File name and folder are ours, inferred from the DOS routines or storage defined here.
; DOS: overlay section 2 (S02); segment 3126; complete original translation unit.
; Windows: GR, from recorded function pairs in the Windows symbol inventory.
; Build profile: masm510; /Mx.
;
; Overlay section S02, code frame 3126, linear 31260-31BC9.
; Genuine assembly, reproduced byte for byte by MASM 5.10.  Evidence against compiler output:
; framed procs save "push si; push di" (MSC always saves DI first, probe ASM-2 in
; work/ovlA/probe), raster operations are selected by self-modifying code
; (instruction templates such as "xor al,ah" are copied over loop instructions with
; "mov cs:[...],ax"), and short near subroutines return with retn inside far procs.
; The far pointers to the 25 entries live in the DGROUP dispatch table at 21A6 (not reconstructed here).
;
; Descriptive symbol notes from DOS (names are ours):
; gfx_vga8_dispatch_pointer: Far pointer initialized to DispatchS02; VGA8 setup installs its
;   raster callbacks through it.
; gfx_vga8_line_step_x: VGA8 Bresenham setup stores +1/-1 according to x2-x1, used for diagonal
;   raster steps.
; gfx_vga8_line_step_y: VGA8 Bresenham setup stores +1/-1 according to y2-y1, used for diagonal
;   raster steps.
; gfx_vga8_line_major_step_y: VGA8 line setup stores y direction, or zero when X is the major
;   axis; used on iterations with negative decision error.
; gfx_vga8_line_major_step_x: VGA8 line setup stores x direction, or zero when Y is the major
;   axis; used on iterations with negative decision error.
; gfx_saved_rect_transfer_active: GSaveRect/restore mark 1 around pixel transfer then clear it;
;   mouse_default_cursor_action saves and restores a word here around cursor save/restore.
;   GSaveRect oversize early return leaves it 1. No reader of its value beyond save/restore
;   found.

_DATA	segment word public 'DATA'
	extrn	_gfx_clip_left_pixels:byte
	extrn	_gfx_clip_right_pixels:byte
	extrn	_gfx_secondary_font:byte
	extrn	_gfx_primary_font_offset:byte
	extrn	_gfx_screen_bitmap_segment:byte
	extrn	_gfx_video_segment:byte
	extrn	_gfx_screen_width_pixels:byte
	extrn	_gfx_screen_height_pixels:byte
	extrn	_gfx_raster_operation:byte
	extrn	_gfx_cursor_draw_lock:byte
	extrn	_gfx_active_font_offset:byte
	extrn	_gfx_active_font_segment:byte
	extrn	_gfx_font_glyph_stride:byte
	extrn	_gfx_font_height_pixels:byte
	extrn	_fontWidth:byte
	extrn	__foreColor:byte
	extrn	_gfx_foreground_high_byte:byte
	extrn	_gfx_background_colour:byte
	extrn	_gfx_background_high_byte:byte
	extrn	_gfx_blit_row_skip_bytes:byte
	extrn	_gfx_screen_row_offsets:byte
	extrn	_cursor_drawn_flag:byte
	extrn	_cursor_update_lock:byte
	extrn	_cursor_drawn_left:byte
	extrn	_cursor_drawn_top:byte
	extrn	_cursor_drawn_bottom:byte
	extrn	_cursor_drawn_right:byte
	extrn	_cursor_show_level:byte
	extrn	_kbd_pointer_suppressed:byte
	extrn	_clip_active_list_segment:byte
; S02 private data (DGROUP:219C-220D): blit scratch words, the dispatch table the game
; calls through, and a far pointer to that table.
; VGA8 Bresenham setup stores +1/-1 according to x2-x1, used for diagonal
; raster steps. Per-call signed word scratch.
_gfx_vga8_line_step_x	dw	0
; VGA8 Bresenham setup stores +1/-1 according to y2-y1, used for diagonal
; raster steps. Per-call signed word scratch.
_gfx_vga8_line_step_y	dw	0
; VGA8 line setup stores y direction, or zero when X is the major axis; used
; on iterations with negative decision error. Per-call signed word scratch.
_gfx_vga8_line_major_step_y	dw	0
; VGA8 line setup stores x direction, or zero when Y is the major axis; used
; on iterations with negative decision error. Per-call signed word scratch.
_gfx_vga8_line_major_step_x	dw	0
	public _gfx_saved_rect_transfer_active
; GSaveRect/restore mark 1 around pixel transfer then clear it;
; mouse_default_cursor_action saves and restores a word here around cursor
; save/restore. GSaveRect oversize early return leaves it 1. No reader of its
; value beyond save/restore found.
_gfx_saved_rect_transfer_active label byte
	dw	0
DispatchS02	label	dword
	dd	_gfx_vga8_gsetattrib
	dd	_gfx_vga8_select_small_font
	dd	_gfx_vga8_select_big_font
	dd	_gfx_vga8_gboxfill
	dd	_gfx_vga8_gpatbox
	dd	_gfx_vga8_ginvbox
	dd	_gfx_vga8_picture_size
	dd	_gfx_vga8_picture_size
	dd	_gfx_vga8_capture_box
	dd	_gfx_vga8_gputpics
	dd	_gfx_vga8_put_picture_raw
	dd	_gfx_vga8_gputimgs
	dd	_gfx_vga8_put_image_raw
	dd	_gfx_vga8_set_or
	dd	_gfx_vga8_set_xor
	dd	_gfx_vga8_set_and
	dd	_gfx_vga8_set_copy
	dd	_gfx_vga8_gline
	dd	_gfx_vga8_draw_line_raw
	dd	_gfx_vga8_dither_box
	dd	_gfx_vga8_restore_text_mode
	dd	_gfx_vga8_tile_noop
	dd	_gfx_vga8_reserved_noop
	dd	_gfx_vga8_set_raster_op
	dd	_gfx_vga8_move_box
; Far pointer initialized to DispatchS02; VGA8 setup installs its raster
; callbacks through it.
_gfx_vga8_dispatch_pointer	dd	DGROUP:DispatchS02
_DATA	ends
DGROUP	group	_DATA

	extrn	_gfx_video_bios_ax:far
	extrn	_gfx_install_driver_callbacks:far
	extrn	_mouse_show_cursor:far
	extrn	_mouse_hide_cursor:far
	extrn	_mouse_refresh_cursor:far
	extrn	_clip_dispatch_rect:far
	extrn	_clip_draw_line:far
	extrn	_clip_blit_bytes:far
	extrn	_clip_blit_mono_byte_stride:far

S02A_TEXT	segment word public 'CODE'
	assume	cs:S02A_TEXT, ds:DGROUP

	public	_gfx_vga8_init_vga256
	public	_gfx_vga8_gsetattrib
	public	_gfx_vga8_restore_text_mode
	public	_gfx_vga8_select_small_font
	public	_gfx_vga8_select_big_font
	public	_gfx_vga8_dither_box
	public	_gfx_vga8_dither_box_raw
	public	_gfx_vga8_gpatbox
	public	_gfx_vga8_pattern_box_raw
	public	_gfx_vga8_gboxfill
	public	_gfx_vga8_ginvbox
	public	_gfx_vga8_picture_size
	public	_gfx_vga8_capture_box
	public	_gfx_vga8_set_xor
	public	_gfx_vga8_set_copy
	public	_gfx_vga8_set_and
	public	_gfx_vga8_set_or
	public	_gfx_vga8_set_raster_op
	public	_gfx_vga8_gputpics
	public	_gfx_vga8_put_picture_raw
	public	_gfx_vga8_gputimgs
	public	_gfx_vga8_put_image_raw
	public	_gfx_vga8_gline
	public	_gfx_vga8_draw_line_raw
	public	_gfx_vga8_tile_noop
	public	_gfx_vga8_reserved_noop
	public	_gfx_vga8_move_box

; Initializes VGA mode 13h at 320?200, builds row offsets and installs the VGA8 drawing callback
; table. The recorded static call path contains no S/R draw or SaveRec write.
_gfx_vga8_init_vga256	proc	far
	push ds
	push es
	push si
	push di
	mov word ptr _gfx_video_segment, 0A000h
	mov cx, 0C8h
	mov word ptr _gfx_screen_height_pixels, cx
	mov word ptr _gfx_screen_width_pixels, 140h
	xor ax, ax
	mov di, OFFSET DGROUP:_gfx_screen_row_offsets
	mov es, word ptr _gfx_screen_bitmap_segment
L0020:
	stosw
	add ax, 140h
	loop L0020
	les si, dword ptr _gfx_vga8_dispatch_pointer
	call far ptr _gfx_install_driver_callbacks
	mov ax, 13h
	push ax
	call far ptr _gfx_video_bios_ax
	pop ax
	xor ax, ax
	pop di
	pop si
	pop es
	pop ds
	retf
_gfx_vga8_init_vga256	endp

; Stores the foreground and background attributes used by subsequent driver drawing calls. The
; recorded static call path contains no S/R draw or SaveRec write.
_gfx_vga8_gsetattrib	proc	far
	push bp
	mov bp, sp
	mov ax, word ptr [bp+6]
	mov word ptr __foreColor, ax
	mov ax, word ptr [bp+8]
	mov word ptr _gfx_background_colour, ax
	pop bp
	retf
_gfx_vga8_gsetattrib	endp

; Returns the adapter to the BIOS text mode selected by this driver. The recorded static call path
; contains no S/R draw or SaveRec write.
_gfx_vga8_restore_text_mode	proc	far
	mov ax, 3
	push ax
	call far ptr _gfx_video_bios_ax
	pop ax
	retf
_gfx_vga8_restore_text_mode	endp

; Selects the VGA8 packed-pixel driver?s small fixed-font metrics and glyph table. The recorded
; static call path contains no S/R draw or SaveRec write.
_gfx_vga8_select_small_font	proc	far
	les bx, dword ptr _gfx_primary_font_offset
	mov word ptr _gfx_active_font_offset, bx
	mov word ptr _gfx_active_font_segment, es
	mov byte ptr _gfx_font_height_pixels, 6
	mov byte ptr _fontWidth, 4
	mov word ptr _gfx_font_glyph_stride, 18h
	retf
_gfx_vga8_select_small_font	endp

; Selects the VGA8 packed-pixel driver?s large fixed-font metrics and glyph table. The recorded
; static call path contains no S/R draw or SaveRec write.
_gfx_vga8_select_big_font	proc	far
	les bx, dword ptr _gfx_secondary_font
	mov word ptr _gfx_active_font_offset, bx
	mov word ptr _gfx_active_font_segment, es
	mov byte ptr _gfx_font_height_pixels, 8
	mov byte ptr _fontWidth, 8
	mov word ptr _gfx_font_glyph_stride, 40h
	retf
_gfx_vga8_select_big_font	endp

; Fills a VGA8 packed-pixel screen rectangle with its dither pattern using the current foreground
; and background attributes. The recorded static call path contains no S/R draw or SaveRec write.
_gfx_vga8_dither_box	proc	far
	mov ax, word ptr _clip_active_list_segment
	and ax, ax
	je _gfx_vga8_dither_box_raw
	mov ax, S02A_TEXT
	push ax
	mov ax, OFFSET _gfx_vga8_dither_box_raw
	push ax
	call far ptr _clip_dispatch_rect
	add sp, 4
	retf
_gfx_vga8_dither_box	endp

; Rasterizes the VGA8 packed-pixel driver?s dither pattern directly into display memory. The
; recorded static call path contains no S/R draw or SaveRec write.
_gfx_vga8_dither_box_raw	proc	far
	push bp
	mov bp, sp
	sub sp, 6
	push si
	push di
	inc byte ptr _gfx_cursor_draw_lock
	test byte ptr _cursor_update_lock, 0FFh
	jne L00EA
	mov ax, word ptr [bp+8]
	mov dx, word ptr [bp+0Ch]
	cmp ax, word ptr _cursor_drawn_bottom
	jg L00EA
	cmp dx, word ptr _cursor_drawn_top
	jl L00EA
	mov ax, word ptr [bp+6]
	mov dx, word ptr [bp+0Ah]
	cmp ax, word ptr _cursor_drawn_right
	jg L00EA
	cmp dx, word ptr _cursor_drawn_left
	jl L00EA
	call far ptr _mouse_hide_cursor
L00EA:
	mov ax, word ptr [bp+6]
	cmp ax, word ptr [bp+0Ah]
	jb L00F8
	xchg word ptr [bp+0Ah], ax
	xchg word ptr [bp+6], ax
L00F8:
	mov ax, word ptr [bp+8]
	cmp ax, word ptr [bp+0Ch]
	jb L0106
	xchg word ptr [bp+0Ch], ax
	xchg word ptr [bp+8], ax
L0106:
	mov es, word ptr _gfx_video_segment
	mov bx, word ptr [bp+8]
	mov si, bx
	mov cx, word ptr [bp+0Ch]
	sub cx, bx
	mov word ptr [bp+8], cx
	mov cx, word ptr [bp+6]
	mov dx, cx
	add dx, bx
	mov dh, 0FFh
	and dl, 1
	je L0129
	dec dl
	xchg dl, dh
L0129:
	add bx, bx
	mov di, word ptr [bx+_gfx_screen_row_offsets]
	mov bh, al
	add di, cx
	mov ax, word ptr [bp+0Ah]
	sub ax, cx
	mov bx, word ptr [bp+8]
L013B:
	mov si, di
	mov cx, ax
L013F:
	or byte ptr es:[di], dl
	xchg dl, dh
	inc di
	loop L013F
	mov di, si
	add di, 140h
	xchg dl, dh
	dec bl
	jne L013B
	test byte ptr _cursor_update_lock, 0FFh
	jne L017B
	test byte ptr _cursor_show_level, 0FFh
	je L016F
	test byte ptr _cursor_drawn_flag, 0FFh
	je L017B
	call far ptr _mouse_refresh_cursor
	jmp short L017B
L016F:
	test byte ptr _kbd_pointer_suppressed, 0FFh
	jne L017B
	call far ptr _mouse_show_cursor
L017B:
	dec byte ptr _gfx_cursor_draw_lock
	pop di
	pop si
	mov sp, bp
	pop bp
	retf
_gfx_vga8_dither_box_raw	endp

; Fills a VGA8 packed-pixel screen rectangle with the currently selected pattern. The recorded
; static call path contains no S/R draw or SaveRec write.
_gfx_vga8_gpatbox	proc	far
	mov ax, word ptr _clip_active_list_segment
	and ax, ax
	je _gfx_vga8_pattern_box_raw
	mov ax, S02A_TEXT
	push ax
	mov ax, OFFSET _gfx_vga8_pattern_box_raw
	push ax
	call far ptr _clip_dispatch_rect
	add sp, 4
	retf
_gfx_vga8_gpatbox	endp

; Rasterizes the selected fill pattern directly into the VGA8 packed-pixel driver?s display
; memory. The recorded static call path contains no S/R draw or SaveRec write.
_gfx_vga8_pattern_box_raw	proc	far
	push bp
	mov bp, sp
	sub sp, 6
	push si
	push di
	inc byte ptr _gfx_cursor_draw_lock
	test byte ptr _cursor_update_lock, 0FFh
	jne L01D9
	mov ax, word ptr [bp+8]
	mov dx, word ptr [bp+0Ch]
	cmp ax, word ptr _cursor_drawn_bottom
	jg L01D9
	cmp dx, word ptr _cursor_drawn_top
	jl L01D9
	mov ax, word ptr [bp+6]
	mov dx, word ptr [bp+0Ah]
	cmp ax, word ptr _cursor_drawn_right
	jg L01D9
	cmp dx, word ptr _cursor_drawn_left
	jl L01D9
	call far ptr _mouse_hide_cursor
L01D9:
	mov ax, word ptr [bp+6]
	cmp ax, word ptr [bp+0Ah]
	jb L01E7
	xchg word ptr [bp+0Ah], ax
	xchg word ptr [bp+6], ax
L01E7:
	mov ax, word ptr [bp+8]
	cmp ax, word ptr [bp+0Ch]
	jb L01F5
	xchg word ptr [bp+0Ch], ax
	xchg word ptr [bp+8], ax
L01F5:
	mov es, word ptr _gfx_video_segment
	mov bx, word ptr [bp+8]
	mov si, bx
	mov cx, word ptr [bp+0Ch]
	sub cx, bx
	mov word ptr [bp+8], cx
	mov cx, word ptr [bp+6]
	mov ax, cx
	add ax, bx
	mov dh, byte ptr _gfx_foreground_high_byte
	mov dl, byte ptr _gfx_background_high_byte
	and al, 1
	je L021B
	xchg dl, dh
L021B:
	add bx, bx
	mov di, word ptr [bx+_gfx_screen_row_offsets]
	mov bh, al
	add di, cx
	mov ax, word ptr [bp+0Ah]
	sub ax, cx
	mov bx, word ptr [bp+8]
L022D:
	mov si, di
	mov cx, ax
L0231:
	mov byte ptr es:[di], dl
	xchg dl, dh
	inc di
	loop L0231
	mov di, si
	add di, 140h
	test ax, 1
	jne L0246
	xchg dl, dh
L0246:
	dec bl
	jne L022D
	test byte ptr _cursor_update_lock, 0FFh
	jne L0272
	test byte ptr _cursor_show_level, 0FFh
	je L0266
	test byte ptr _cursor_drawn_flag, 0FFh
	je L0272
	call far ptr _mouse_refresh_cursor
	jmp short L0272
L0266:
	test byte ptr _kbd_pointer_suppressed, 0FFh
	jne L0272
	call far ptr _mouse_show_cursor
L0272:
	dec byte ptr _gfx_cursor_draw_lock
	pop di
	pop si
	mov sp, bp
	pop bp
	retf
_gfx_vga8_pattern_box_raw	endp

; Fills a screen rectangle using the active driver?s foreground and fill attributes. The recorded
; static call path contains no S/R draw or SaveRec write.
_gfx_vga8_gboxfill	proc	far
	mov ax, word ptr _clip_active_list_segment
	and ax, ax
	je L0294
	mov ax, S02A_TEXT
	push ax
	mov ax, OFFSET L0294
	push ax
	call far ptr _clip_dispatch_rect
	add sp, 4
	retf
L0294:
	push bp
	mov bp, sp
	push si
	push di
	mov bx, word ptr [bp+8]
	add bx, bx
	mov di, word ptr [bx+_gfx_screen_row_offsets]
	mov ax, word ptr [bp+6]
	cmp ax, word ptr [bp+0Ah]
	jb L02B0
	xchg word ptr [bp+0Ah], ax
	xchg word ptr [bp+6], ax
L02B0:
	mov ax, word ptr [bp+8]
	cmp ax, word ptr [bp+0Ch]
	jb L02BE
	xchg word ptr [bp+0Ch], ax
	xchg word ptr [bp+8], ax
L02BE:
	inc byte ptr _gfx_cursor_draw_lock
	test byte ptr _cursor_update_lock, 0FFh
	jne L02F2
	mov ax, word ptr [bp+8]
	mov dx, word ptr [bp+0Ch]
	cmp ax, word ptr _cursor_drawn_bottom
	jg L02F2
	cmp dx, word ptr _cursor_drawn_top
	jl L02F2
	mov ax, word ptr [bp+6]
	mov dx, word ptr [bp+0Ah]
	cmp ax, word ptr _cursor_drawn_right
	jg L02F2
	cmp dx, word ptr _cursor_drawn_left
	jl L02F2
	call far ptr _mouse_hide_cursor
L02F2:
	mov dx, word ptr [bp+0Eh]
	mov es, word ptr _gfx_video_segment
	mov bx, word ptr [bp+8]
	mov cx, word ptr [bp+0Ch]
	sub cx, bx
	je L0381
	mov dl, cl
	add bx, bx
	mov di, word ptr [bx+_gfx_screen_row_offsets]
	mov ax, word ptr [bp+6]
	add di, ax
	mov bx, word ptr [bp+0Ah]
	sub bx, ax
	je L0381
	test byte ptr _gfx_raster_operation, 0FFh
	jne L0369
	mov al, dh
	mov ah, al
	test di, 1
	jne L0341
L0328:
	mov si, di
	mov cx, bx
	shr cx, 1
	je L0334
	rep stosw
	jae L0335
L0334:
	stosb
L0335:
	mov di, si
	add di, 140h
	dec dl
	jne L0328
	jmp short L0381
L0341:
	dec cx
	jne L0351
L0344:
	mov byte ptr es:[di], al
	add di, 140h
	dec dl
	jne L0344
	jmp short L0381
L0351:
	mov si, di
	mov cx, bx
	stosb
	shr cx, 1
	rep stosw
	jae L035D
	stosb
L035D:
	mov di, si
	add di, 140h
	dec dl
	jne L0351
	jmp short L0381
L0369:
	mov si, di
	mov cx, bx
L036D:
	mov al, dh
	mov ah, byte ptr es:[di]
L0372:
	and al, al
	stosb
	loop L036D
	mov di, si
	add di, 140h
	dec dl
	jne L0369
L0381:
	test byte ptr _cursor_update_lock, 0FFh
	jne L03A9
	test byte ptr _cursor_show_level, 0FFh
	je L039D
	test byte ptr _cursor_drawn_flag, 0FFh
	je L03A9
	call far ptr _mouse_refresh_cursor
	jmp short L03A9
L039D:
	test byte ptr _kbd_pointer_suppressed, 0FFh
	jne L03A9
	call far ptr _mouse_show_cursor
L03A9:
	dec byte ptr _gfx_cursor_draw_lock
	pop di
	pop si
	pop bp
	retf
_gfx_vga8_gboxfill	endp

; Inverts pixels in the supplied VGA8 packed-pixel screen rectangle. The recorded static call path
; contains no S/R draw or SaveRec write.
_gfx_vga8_ginvbox	proc	far
	push bp
	mov bp, sp
	call near ptr L071B
	mov ax, 0FFFFh
	push ax
	push word ptr [bp+0Ch]
	push word ptr [bp+0Ah]
	push word ptr [bp+8]
	push word ptr [bp+6]
	call far ptr _gfx_vga8_gboxfill
	add sp, 0Ah
	call near ptr L072D
	pop bp
	retf
_gfx_vga8_ginvbox	endp

; Returns the number of driver-format bytes required to capture the requested screen rectangle.
; The recorded static call path contains no S/R draw or SaveRec write.
_gfx_vga8_picture_size	proc	far
	push bp
	mov bp, sp
	mov ax, word ptr [bp+0Ah]
	mov bx, word ptr [bp+6]
	sub ax, bx
	mov bx, word ptr [bp+0Ch]
	sub bx, word ptr [bp+8]
	mul bx
	add ax, 4
	adc dx, 0
	pop bp
	retf
_gfx_vga8_picture_size	endp

; Copies the requested screen rectangle into a caller-provided driver-format bitmap buffer. The
; recorded static call path contains no S/R draw or SaveRec write.
_gfx_vga8_capture_box	proc	far
	push bp
	mov bp, sp
	push si
	push di
	push ds
	inc byte ptr _gfx_cursor_draw_lock
	test byte ptr _cursor_update_lock, 0FFh
	jne L0429
	mov ax, word ptr [bp+8]
	mov dx, word ptr [bp+0Ch]
	cmp ax, word ptr _cursor_drawn_bottom
	jg L0429
	cmp dx, word ptr _cursor_drawn_top
	jl L0429
	mov ax, word ptr [bp+6]
	mov dx, word ptr [bp+0Ah]
	cmp ax, word ptr _cursor_drawn_right
	jg L0429
	cmp dx, word ptr _cursor_drawn_left
	jl L0429
	call far ptr _mouse_hide_cursor
L0429:
	les di, dword ptr [bp+0Eh]
	mov si, word ptr [bp+8]
	add si, si
	mov si, word ptr [si+_gfx_screen_row_offsets]
	mov bx, word ptr [bp+6]
	add si, bx
	mov ax, word ptr [bp+0Ah]
	sub ax, bx
	stosw
	mov dx, word ptr [bp+0Ch]
	sub dx, word ptr [bp+8]
	mov word ptr es:[di], dx
	add di, 2
	mov ds, word ptr _gfx_video_segment
L0450:
	mov bx, si
	mov cx, ax
	rep movsb
	mov si, bx
	add si, 140h
	dec dx
	jne L0450
	pop ds
	test byte ptr _cursor_update_lock, 0FFh
	jne L0488
	test byte ptr _cursor_show_level, 0FFh
	je L047C
	test byte ptr _cursor_drawn_flag, 0FFh
	je L0488
	call far ptr _mouse_refresh_cursor
	jmp short L0488
L047C:
	test byte ptr _kbd_pointer_suppressed, 0FFh
	jne L0488
	call far ptr _mouse_show_cursor
L0488:
	dec byte ptr _gfx_cursor_draw_lock
	pop di
	pop si
	pop bp
	retf
_gfx_vga8_capture_box	endp

; Selects the VGA8 packed-pixel driver?s bitwise-XOR raster operation for subsequent drawing. The
; recorded static call path contains no S/R draw or SaveRec write.
_gfx_vga8_set_xor	proc	far
	mov ax, word ptr cs:L0501
	mov word ptr cs:L06D4, ax
	mov word ptr cs:L05F2, ax
	mov byte ptr _gfx_raster_operation, 18h
	retf
_gfx_vga8_set_xor	endp

; Selects the VGA8 packed-pixel driver?s source-copy raster operation for subsequent drawing. The
; recorded static call path contains no S/R draw or SaveRec write.
_gfx_vga8_set_copy	proc	far
	mov ax, word ptr cs:L0736
	mov word ptr cs:L06D4, ax
	mov word ptr cs:L05F2, ax
	mov byte ptr _gfx_raster_operation, 0
	retf
_gfx_vga8_set_copy	endp

; Selects the VGA8 packed-pixel driver?s bitwise-AND raster operation for subsequent drawing. The
; recorded static call path contains no S/R draw or SaveRec write.
_gfx_vga8_set_and	proc	far
	mov ax, word ptr cs:L04FF
	mov word ptr cs:L06D4, ax
	mov word ptr cs:L05F2, ax
	mov byte ptr _gfx_raster_operation, 8
	retf
_gfx_vga8_set_and	endp

; Selects the VGA8 packed-pixel driver?s bitwise-OR raster operation for subsequent drawing. The
; recorded static call path contains no S/R draw or SaveRec write.
_gfx_vga8_set_or	proc	far
	mov ax, word ptr cs:L0503
	mov word ptr cs:L06D4, ax
	mov word ptr cs:L05F2, ax
	mov byte ptr _gfx_raster_operation, 10h
	retf
_gfx_vga8_set_or	endp

; Selects the raster operation encoded by the supplied graphics operation value. The recorded
; static call path contains no S/R draw or SaveRec write.
_gfx_vga8_set_raster_op	proc	far
	push bp
	mov bp, sp
	push cs
	mov ax, word ptr [bp+6]
	cmp al, 10h
	jne L04E8
	call near ptr _gfx_vga8_set_or
	jmp short L04FD
L04E8:
	cmp al, 18h
	jne L04F1
	call near ptr _gfx_vga8_set_xor
	jmp short L04FD
L04F1:
	cmp al, 8
	jne L04FA
	call near ptr _gfx_vga8_set_and
	jmp short L04FD
L04FA:
	call near ptr _gfx_vga8_set_copy
L04FD:
	pop bp
	retf
L04FF:
	and al, ah
L0501:
	xor al, ah
L0503:
	or al, ah
_gfx_vga8_set_raster_op	endp

; Dispatches a picture draw using the active driver?s picture format and clipping state. The
; recorded static call path contains no S/R draw or SaveRec write.
_gfx_vga8_gputpics	proc	far
	mov ax, word ptr _clip_active_list_segment
	and ax, ax
	je _gfx_vga8_put_picture_raw
	call far ptr _clip_blit_bytes
	retf
_gfx_vga8_gputpics	endp

; Transfers picture pixels from the caller?s bitmap to the driver screen using its native pixel
; layout. The recorded static call path contains no S/R draw or SaveRec write.
_gfx_vga8_put_picture_raw	proc	far
	push bp
	mov bp, sp
	sub sp, 2
	push si
	push di
	push ds
	inc byte ptr _gfx_cursor_draw_lock
	test byte ptr _cursor_update_lock, 0FFh
	jne L055B
	mov ax, word ptr [bp+8]
	mov dx, word ptr [bp+10h]
	add dx, ax
	cmp ax, word ptr _cursor_drawn_bottom
	jg L055B
	cmp dx, word ptr _cursor_drawn_top
	jl L055B
	mov ax, word ptr [bp+6]
	mov dx, word ptr [bp+0Eh]
	add dx, ax
	sub dx, word ptr _gfx_clip_right_pixels
	add ax, word ptr _gfx_clip_left_pixels
	cmp ax, word ptr _cursor_drawn_right
	jg L055B
	cmp dx, word ptr _cursor_drawn_left
	jl L055B
	call far ptr _mouse_hide_cursor
L055B:
	mov ax, word ptr [bp+8]
	mov es, word ptr _gfx_video_segment
	mov di, ax
	add di, di
	mov di, word ptr [di+_gfx_screen_row_offsets]
	add di, word ptr [bp+6]
	mov ax, word ptr _gfx_clip_left_pixels
	mov dx, word ptr _gfx_clip_right_pixels
	mov bx, word ptr [bp+0Eh]
	and ax, ax
	jne L05D2
	and dx, dx
	jne L05D2
	cmp bx, 8
	jne L05D2
	cmp byte ptr _gfx_raster_operation, 0
	jne L05D2
	mov bx, 4
	mov ax, word ptr [bp+10h]
	lds si, dword ptr [bp+0Ah]
L0594:
	mov cx, bx
	rep movsw
	add di, 138h
	dec ax
	jne L0594
	pop ds
	test byte ptr _cursor_update_lock, 0FFh
	jne L05C8
	test byte ptr _cursor_show_level, 0FFh
	je L05BC
	test byte ptr _cursor_drawn_flag, 0FFh
	je L05C8
	call far ptr _mouse_refresh_cursor
	jmp short L05C8
L05BC:
	test byte ptr _kbd_pointer_suppressed, 0FFh
	jne L05C8
	call far ptr _mouse_show_cursor
L05C8:
	dec byte ptr _gfx_cursor_draw_lock
	pop di
	pop si
	mov sp, bp
	pop bp
	retf
L05D2:
	add di, ax
	add dx, ax
	sub bx, dx
	lds si, dword ptr [bp+0Ah]
	add si, ax
	test bx, 1
	jne L05EB
	assume ss:DGROUP
	cmp byte ptr ss:_gfx_raster_operation, 0
	assume ss:nothing
	jne L05EB
L05EB:
	push di
	mov cx, bx
L05EE:
	mov ah, byte ptr es:[di]
	lodsb
L05F2:
	and al, al
	stosb
	loop L05EE
	add si, dx
	pop di
	add di, 140h
	dec word ptr [bp+10h]
	jne L05EB
	pop ds
	test byte ptr _cursor_update_lock, 0FFh
	jne L062C
	test byte ptr _cursor_show_level, 0FFh
	je L0620
	test byte ptr _cursor_drawn_flag, 0FFh
	je L062C
	call far ptr _mouse_refresh_cursor
	jmp short L062C
L0620:
	test byte ptr _kbd_pointer_suppressed, 0FFh
	jne L062C
	call far ptr _mouse_show_cursor
L062C:
	dec byte ptr _gfx_cursor_draw_lock
	pop di
	pop si
	mov sp, bp
	pop bp
	retf
_gfx_vga8_put_picture_raw	endp

; Dispatches an image draw through the active driver?s image format and clipping state. The
; recorded static call path contains no S/R draw or SaveRec write.
_gfx_vga8_gputimgs	proc	far
	mov ax, word ptr _clip_active_list_segment
	and ax, ax
	je _gfx_vga8_put_image_raw
	call far ptr _clip_blit_mono_byte_stride
	retf
_gfx_vga8_gputimgs	endp

; Transfers image pixels from the caller?s bitmap to the driver screen using its native pixel
; layout. The recorded static call path contains no S/R draw or SaveRec write.
_gfx_vga8_put_image_raw	proc	far
	push bp
	mov bp, sp
	sub sp, 2
	push si
	push di
	push ds
	inc byte ptr _gfx_cursor_draw_lock
	test byte ptr _cursor_update_lock, 0FFh
	jne L068C
	mov ax, word ptr [bp+8]
	mov dx, word ptr [bp+10h]
	add dx, ax
	cmp ax, word ptr _cursor_drawn_bottom
	jg L068C
	cmp dx, word ptr _cursor_drawn_top
	jl L068C
	mov ax, word ptr [bp+6]
	mov dx, word ptr [bp+0Eh]
	add dx, ax
	sub dx, word ptr _gfx_clip_right_pixels
	add ax, word ptr _gfx_clip_left_pixels
	cmp ax, word ptr _cursor_drawn_right
	jg L068C
	cmp dx, word ptr _cursor_drawn_left
	jl L068C
	call far ptr _mouse_hide_cursor
L068C:
	mov di, word ptr [bp+8]
	add di, di
	mov di, word ptr [di+_gfx_screen_row_offsets]
	mov es, word ptr _gfx_video_segment
	add di, word ptr [bp+6]
	mov ax, word ptr _gfx_clip_left_pixels
	mov dx, word ptr _gfx_clip_right_pixels
	add di, ax
	add dx, ax
	mov word ptr _gfx_blit_row_skip_bytes, dx
	mov bx, word ptr [bp+0Eh]
	sub bx, dx
	mov dh, byte ptr _gfx_background_high_byte
	mov dl, byte ptr _gfx_foreground_high_byte
	lds si, dword ptr [bp+0Ah]
	add si, ax
	mov ax, word ptr [bp+10h]
	mov word ptr [bp-2], ax
L06C3:
	push di
	mov cx, bx
L06C6:
	lodsb
	mov ah, al
	not ah
	and al, dl
	and ah, dh
	or al, ah
	mov ah, byte ptr es:[di]
L06D4:
	and al, al
	stosb
	loop L06C6
	assume ss:DGROUP
	add si, word ptr ss:_gfx_blit_row_skip_bytes
	assume ss:nothing
	pop di
	add di, 140h
	dec word ptr [bp-2]
	jne L06C3
	pop ds
	test byte ptr _cursor_update_lock, 0FFh
	jne L0711
	test byte ptr _cursor_show_level, 0FFh
	je L0705
	test byte ptr _cursor_drawn_flag, 0FFh
	je L0711
	call far ptr _mouse_refresh_cursor
	jmp short L0711
L0705:
	test byte ptr _kbd_pointer_suppressed, 0FFh
	jne L0711
	call far ptr _mouse_show_cursor
L0711:
	dec byte ptr _gfx_cursor_draw_lock
	pop di
	pop si
	mov sp, bp
	pop bp
	retf
L071B:
	mov ax, word ptr cs:L0501
	mov word ptr cs:L0372, ax
	retn
	mov ax, word ptr cs:L0503
	mov word ptr cs:L0372, ax
	retn
L072D:
	mov ax, word ptr cs:L0736
	mov word ptr cs:L0372, ax
	retn
L0736:
	and al, al
	not al
_gfx_vga8_put_image_raw	endp

; Draws a line between the supplied endpoints through the mode-specific rasterizer. The recorded
; static call path contains no S/R draw or SaveRec write.
_gfx_vga8_gline	proc	far
	mov ax, word ptr _clip_active_list_segment
	and ax, ax
	je _gfx_vga8_draw_line_raw
	call far ptr _clip_draw_line
	retf
_gfx_vga8_gline	endp

; Rasterizes a line directly into the VGA8 packed-pixel driver?s display memory using the current
; raster operation. The recorded static call path contains no S/R draw or SaveRec write.
_gfx_vga8_draw_line_raw	proc	far
	push bp
	mov bp, sp
	push si
	push di
	inc byte ptr _gfx_cursor_draw_lock
	test byte ptr _cursor_update_lock, 0FFh
	jne L078A
	mov ax, word ptr [bp+8]
	mov dx, word ptr [bp+0Ch]
	cmp ax, dx
	jle L0762
	xchg dx, ax
L0762:
	cmp ax, word ptr _cursor_drawn_bottom
	jg L078A
	cmp dx, word ptr _cursor_drawn_top
	jl L078A
	mov ax, word ptr [bp+6]
	mov dx, word ptr [bp+0Ah]
	cmp ax, dx
	jle L0779
	xchg dx, ax
L0779:
	cmp ax, word ptr _cursor_drawn_right
	jg L078A
	cmp dx, word ptr _cursor_drawn_left
	jl L078A
	call far ptr _mouse_hide_cursor
L078A:
	mov bx, word ptr [bp+0Eh]
	mov bl, bh
	push bx
	mov ax, word ptr [bp+6]
	mov bx, word ptr [bp+8]
	mov es, word ptr [bp+0Ch]
	mov bp, word ptr [bp+0Ah]
	mov si, 1
	mov di, 1
	mov dx, es
	sub dx, bx
	jge L07AC
	neg di
	neg dx
L07AC:
	mov word ptr _gfx_vga8_line_step_y, di
	mov cx, bp
	sub cx, ax
	jge L07BA
	neg si
	neg cx
L07BA:
	mov word ptr _gfx_vga8_line_step_x, si
	cmp cx, dx
	jge L07C9
	xor si, si
	xchg cx, dx
	jmp L07CB
L07C9:
	xor di, di
L07CB:
	mov word ptr _gfx_vga8_line_major_step_x, si
	mov word ptr _gfx_vga8_line_major_step_y, di
	mov si, ax
	mov di, bx
	mov ax, dx
	shl ax, 1
	mov dx, ax
	sub ax, cx
	mov bx, ax
	sub ax, cx
	inc cx
	mov bp, word ptr _gfx_video_segment
	mov es, bp
	pop bp
L07EB:
	push ax
	push di
	shl di, 1
	mov di, word ptr [di+_gfx_screen_row_offsets]
	mov ax, si
	add di, ax
	mov ax, bp
	mov byte ptr es:[di], al
	pop di
	pop ax
	cmp bx, 0
	jge L0812
	add si, word ptr _gfx_vga8_line_major_step_x
	add di, word ptr _gfx_vga8_line_major_step_y
	add bx, dx
	loop L07EB
	jmp L081E
L0812:
	add si, word ptr _gfx_vga8_line_step_x
	add di, word ptr _gfx_vga8_line_step_y
	add bx, ax
	loop L07EB
L081E:
	test byte ptr _cursor_update_lock, 0FFh
	jne L0846
	test byte ptr _cursor_show_level, 0FFh
	je L083A
	test byte ptr _cursor_drawn_flag, 0FFh
	je L0846
	call far ptr _mouse_refresh_cursor
	jmp short L0846
L083A:
	test byte ptr _kbd_pointer_suppressed, 0FFh
	jne L0846
	call far ptr _mouse_show_cursor
L0846:
	dec byte ptr _gfx_cursor_draw_lock
	pop di
	pop si
	pop bp
	retf
_gfx_vga8_draw_line_raw	endp

; Returns without drawing a tile; this driver?s tile callback is intentionally empty. The recorded
; static call path contains no S/R draw or SaveRec write.
_gfx_vga8_tile_noop	proc	far
	push bp
	mov bp, sp
	push si
	push di
	pop di
	pop si
	pop bp
	retf
_gfx_vga8_tile_noop	endp

; Returns without work from a reserved driver callback slot. The recorded static call path
; contains no S/R draw or SaveRec write.
_gfx_vga8_reserved_noop	proc	far
	push bp
	mov bp, sp
	push si
	push di
	pop di
	pop si
	pop bp
	retf
_gfx_vga8_reserved_noop	endp

; Copies a screen rectangle from one display position to another using the VGA8 packed-pixel
; driver?s native pixel layout. The recorded static call path contains no S/R draw or SaveRec
; write.
_gfx_vga8_move_box	proc	far
	push bp
	mov bp, sp
	push si
	push di
	push ds
	inc byte ptr _gfx_cursor_draw_lock
	test byte ptr _cursor_update_lock, 0FFh
	jne L089D
	mov ax, word ptr [bp+8]
	mov dx, word ptr [bp+0Ch]
	cmp ax, word ptr _cursor_drawn_bottom
	jg L089D
	cmp dx, word ptr _cursor_drawn_top
	jl L089D
	mov ax, word ptr [bp+6]
	mov dx, word ptr [bp+0Ah]
	cmp ax, word ptr _cursor_drawn_right
	jg L089D
	cmp dx, word ptr _cursor_drawn_left
	jl L089D
	call far ptr _mouse_hide_cursor
	jmp L08D0
L089D:
	mov ax, word ptr [bp+0Eh]
	mov dx, ax
	add dx, word ptr [bp+0Ah]
	sub dx, word ptr [bp+6]
	cmp ax, word ptr _cursor_drawn_right
	jg L08D0
	cmp dx, word ptr _cursor_drawn_left
	jl L08D0
	mov ax, word ptr [bp+10h]
	mov dx, ax
	add dx, word ptr [bp+0Ch]
	sub dx, word ptr [bp+8]
	cmp ax, word ptr _cursor_drawn_bottom
	jg L08D0
	cmp dx, word ptr _cursor_drawn_top
	jl L08D0
	call far ptr _mouse_hide_cursor
L08D0:
	mov cx, word ptr [bp+10h]
	mov dx, 140h
	mov ax, word ptr [bp+8]
	cmp ax, cx
	jge L08E7
	mov ax, word ptr [bp+0Ch]
	add cx, ax
	sub cx, word ptr [bp+8]
	neg dx
L08E7:
	mov si, ax
	add si, si
	mov si, word ptr [si+_gfx_screen_row_offsets]
	mov di, cx
	add di, di
	mov di, word ptr [di+_gfx_screen_row_offsets]
	mov ax, word ptr [bp+6]
	mov cx, ax
	add si, ax
	mov bx, word ptr [bp+0Eh]
	add di, bx
	mov bx, ax
	mov ax, word ptr [bp+0Ah]
	sub ax, bx
	inc ax
	cmp cx, word ptr [bp+0Eh]
	jge L091B
	std
	add dx, ax
	add di, ax
	dec di
	add si, ax
	dec si
	jmp short L091D
L091B:
	sub dx, ax
L091D:
	mov bx, word ptr _gfx_video_segment
	mov ds, bx
	mov es, bx
	mov bx, word ptr [bp+0Ch]
	sub bx, word ptr [bp+8]
	inc bx
L092C:
	mov cx, ax
	rep movsb
	add di, dx
	add si, dx
	dec bx
	jne L092C
	cld
	pop ds
	test byte ptr _cursor_update_lock, 0FFh
	jne L0961
	test byte ptr _cursor_show_level, 0FFh
	je L0955
	test byte ptr _cursor_drawn_flag, 0FFh
	je L0961
	call far ptr _mouse_refresh_cursor
	jmp short L0961
L0955:
	test byte ptr _kbd_pointer_suppressed, 0FFh
	jne L0961
	call far ptr _mouse_show_cursor
L0961:
	dec byte ptr _gfx_cursor_draw_lock
	pop di
	pop si
	pop bp
	retf
_gfx_vga8_move_box	endp

S02A_TEXT	ends
	end
