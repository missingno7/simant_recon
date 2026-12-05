; Supplies screen, bitmap and raster operations for the monochrome display paths. Mode setup
; includes Hercules CRTC programming and the shared monochrome driver dispatch table.
; File name and folder are ours, inferred from the DOS routines or storage defined here.
; DOS: overlay section 1 (S01); segment 3126; complete original translation unit.
; Windows: GR, from recorded function pairs in the Windows symbol inventory.
; Build profile: masm510; /Mx.
;
; Overlay section S01, code frame 3126, linear 31260-328EA.
; Genuine assembly, reproduced byte for byte by MASM 5.10.  Evidence against compiler output:
; framed procs save "push si; push di" (MSC always saves DI first, probe ASM-2 in
; work/ovlA/probe), raster operations are selected by self-modifying code
; (instruction templates copied over loop instructions with "mov cs:[...],ax"), and near
; subroutines return with retn inside far procs.  gfx_mono_set_mda_text reprograms the 6845 CRTC
; from the DGROUP table gfx_mda_text_crtc_values and sets BIOS video mode 7 (Hercules/MDA text) directly.
; The far pointers to the 25 entries live in the DGROUP dispatch table at 211A (not reconstructed here).
;
; Descriptive symbol notes from DOS (names are ours):
; gfx_mono_dispatch_pointer: Far pointer initialized to DispatchS01; mono mode setup copies the
;   25-entry driver dispatch through it.
; gfx_mda_text_crtc_values: Twelve bytes passed by gfx_mono_set_mda_text to the 6845
;   register-programming loop before setting BIOS mode 7.
; gfx_mono_bios_mode: mono mode setup stores 40h/11h/0Fh/10h then passes this word to
;   gfx_video_bios_ax (INT10h).
; gfx_hercules_crtc_values: gfx_mono_set_hercules_graphics passes these 12 bytes to the 6845
;   register-programming loop before setting BIOS mode storage to 6.
; gfx_mono_row_pattern_scratch: mono fill saves the selected row-pattern byte before its row
;   helper and reloads BH afterwards.

_DATA	segment word public 'DATA'
	extrn	_gfx_clip_left_pixels:byte
	extrn	_gfx_clip_right_pixels:byte
	extrn	_gfx_pixel_bit_masks:byte
	extrn	_gfx_row_scratch:byte
	extrn	_gfx_secondary_font:byte
	extrn	_gfx_primary_font_offset:byte
	extrn	_gfx_screen_bitmap_offset:byte
	extrn	_gfx_screen_bitmap_segment:byte
	extrn	_gfx_video_segment:byte
	extrn	_gfx_screen_width_pixels:byte
	extrn	_gfx_screen_height_pixels:byte
	extrn	_gfx_screen_row_bytes:byte
	extrn	_gfx_left_edge_masks:byte
	extrn	_gfx_right_edge_masks:byte
	extrn	_gfx_raster_operation:byte
	extrn	_gfx_cursor_draw_lock:byte
	extrn	_gfx_active_font_offset:byte
	extrn	_gfx_active_font_segment:byte
	extrn	_gfx_font_glyph_stride:byte
	extrn	_gfx_font_height_pixels:byte
	extrn	__foreColor:byte
	extrn	_gfx_background_colour:byte
	extrn	_gfx_fill_pattern:byte
	extrn	_gfx_fill_pattern_offset:byte
	extrn	_gfx_blit_row_skip_bytes:byte
	extrn	_gfx_blit_left_edge_mask:byte
	extrn	_gfx_blit_right_edge_mask:byte
	extrn	_gfx_blit_bit_shift:byte
	extrn	_gfx_blit_leading_byte_carry:byte
	extrn	_gfx_mono_blit_span_bytes:byte
	extrn	_gfx_blit_source_row_bytes:byte
	extrn	_gfx_screen_row_offsets:byte
	extrn	_gfx_mono_fill_patterns:byte
	extrn	_cursor_drawn_flag:byte
	extrn	_cursor_update_lock:byte
	extrn	_cursor_drawn_left:byte
	extrn	_cursor_drawn_top:byte
	extrn	_cursor_drawn_bottom:byte
	extrn	_cursor_drawn_right:byte
	extrn	_cursor_show_level:byte
	extrn	_kbd_pointer_suppressed:byte
	extrn	_clip_active_list_segment:byte
	extrn	_gfx_copy_screen_rect_hook:byte
; S01 private data (DGROUP:2118-219B): raster scratch byte, the dispatch table the game
; calls through, a far pointer to it, the text-mode page word and the 6845 CRTC tables
; (gfx_mono_set_mda_text programs the CRTC from _gfx_mda_text_crtc_values).
; mono fill saves the selected row-pattern byte before its row helper and
; reloads BH afterwards. Temporary byte, not persistent pattern configuration.
_gfx_mono_row_pattern_scratch	db	0
	db	0
DispatchS01	label	dword
	dd	_gfx_mono_gsetattrib
	dd	_gfx_mono_select_small_font
	dd	_gfx_mono_select_big_font
	dd	_gfx_mono_fill_or_pattern_box
	dd	_gfx_mono_fill_or_pattern_box
	dd	_gfx_mono_ginvbox
	dd	_gfx_mono_picture_size
	dd	_gfx_mono_picture_size
	dd	_gfx_mono_capture_box
	dd	_gfx_mono_gputpics
	dd	_gfx_mono_put_picture_raw
	dd	_gfx_mono_gputimgs
	dd	_gfx_mono_put_image_raw
	dd	_gfx_mono_set_or
	dd	_gfx_mono_set_xor
	dd	_gfx_mono_set_and
	dd	_gfx_mono_set_copy
	dd	_gfx_mono_gline
	dd	_gfx_mono_draw_line_raw
	dd	_gfx_mono_dither_box
	dd	_gfx_mono_restore_text_mode
	dd	_gfx_mono_tile_noop
	dd	_gfx_mono_reserved_noop
	dd	_gfx_mono_set_raster_op
	dd	_gfx_mono_move_box
; Far pointer initialized to DispatchS01; mono mode setup copies the 25-entry
; driver dispatch through it.
_gfx_mono_dispatch_pointer	dd	DGROUP:DispatchS01
; mono mode setup stores 40h/11h/0Fh/10h then passes this word to
; gfx_video_bios_ax (INT10h). Stored selected BIOS mode value, initialized
; 10h.
_gfx_mono_bios_mode	dw	0010h
; gfx_mono_set_hercules_graphics passes these 12 bytes to the 6845
; register-programming loop before setting BIOS mode storage to 6.
_gfx_hercules_crtc_values	db	035h, 02Dh, 02Eh, 7, 05Bh, 2, 057h, 057h, 2, 3, 0, 0
; Twelve bytes passed by gfx_mono_set_mda_text to the 6845
; register-programming loop before setting BIOS mode 7. Immutable register
; values, not pixel data.
_gfx_mda_text_crtc_values	db	061h, 050h, 052h, 00Fh, 019h, 6, 019h, 019h, 2, 00Dh, 00Bh, 00Ch
_DATA	ends
DGROUP	group	_DATA

	extrn	_gfx_video_bios_ax:far
	extrn	_gfx_install_driver_callbacks:far
	extrn	_mouse_show_cursor:far
	extrn	_mouse_hide_cursor:far
	extrn	_mouse_refresh_cursor:far
	extrn	_clip_dispatch_rect:far
	extrn	_clip_draw_line:far
	extrn	_clip_blit_mono_indexed:far
	extrn	_clip_blit_planar:far

S01A_TEXT	segment word public 'CODE'
	assume	cs:S01A_TEXT, ds:DGROUP

	public	_gfx_mono_init_banked_640x400
	public	_gfx_mono_init_ega480_mono
	public	_gfx_mono_init_ega350_mono
	public	_gfx_mono_init_hercules
	public	_gfx_mono_gsetattrib
	public	_gfx_mono_select_small_font
	public	_gfx_mono_select_big_font
	public	_gfx_mono_dither_box
	public	_gfx_mono_fill_or_pattern_box
	public	_gfx_mono_ginvbox
	public	_gfx_mono_picture_size
	public	_gfx_mono_capture_box
	public	_gfx_mono_gputimgs
	public	_gfx_mono_put_image_raw
	public	_gfx_mono_shift_mono_image_row
	public	_gfx_mono_gputpics
	public	_gfx_mono_put_picture_raw
	public	_gfx_mono_prepare_bitmap_row
	public	_gfx_mono_blit_row_rop
	public	_gfx_mono_blit_row_copy
	public	_gfx_mono_shift_bitmap_row
	public	_gfx_mono_set_xor
	public	_gfx_mono_set_copy
	public	_gfx_mono_set_and
	public	_gfx_mono_set_or
	public	_gfx_mono_set_raster_op
	public	_gfx_mono_gline
	public	_gfx_mono_draw_line_raw
	public	_gfx_mono_reset_gc
	public	_gfx_mono_tile_noop
	public	_gfx_mono_reserved_noop
	public	_gfx_mono_restore_text_mode
	public	_gfx_mono_move_linear_box
	public	_gfx_mono_move_box
	public	_gfx_mono_move_box_640x400
	public	_gfx_mono_draw_life_tile
	public	_gfx_mono_compose_life_tile
	public	_gfx_mono_set_hercules_graphics
	public	_gfx_mono_set_mda_text
	public	_gfx_mono_program_mono_crtc

; Initializes the banked 640?400 monochrome display, including row offsets, callback table and
; BIOS mode. The recorded static call path contains no S/R draw or SaveRec write.
_gfx_mono_init_banked_640x400	proc	far
	push bp
	mov bp, sp
	sub sp, 2
	push ds
	push es
	push si
	push di
	mov word ptr _gfx_video_segment, 0B800h
	mov cx, 190h
	mov word ptr _gfx_screen_height_pixels, cx
	mov word ptr _gfx_screen_width_pixels, 280h
	xor ax, ax
	mov di, OFFSET DGROUP:_gfx_screen_row_offsets
	mov es, word ptr _gfx_screen_bitmap_segment
L0026:
	stosw
	add ax, 2000h
	jns L002F
	add ax, 8050h
L002F:
	loop L0026
	les si, dword ptr _gfx_mono_dispatch_pointer
	call far ptr _gfx_install_driver_callbacks
	lea bx, _gfx_copy_screen_rect_hook
	mov ax, 11F0h
	mov word ptr [bx], ax
	xor ax, ax
	mov es, ax
	mov al, byte ptr es:[449h]
	mov word ptr _gfx_screen_bitmap_offset, ax
	mov word ptr _gfx_mono_bios_mode, 40h
	push word ptr _gfx_mono_bios_mode
	call far ptr _gfx_video_bios_ax
	pop ax
	xor ax, ax
	pop di
	pop si
	pop es
	pop ds
	mov sp, bp
	pop bp
	retf
_gfx_mono_init_banked_640x400	endp

; Initializes 640?480 monochrome EGA mode and its raster dispatch table. The recorded static call
; path contains no S/R draw or SaveRec write.
_gfx_mono_init_ega480_mono	proc	far
	push bp
	mov bp, sp
	sub sp, 6
	push ds
	push es
	push si
	push di
	mov cx, 1E0h
	mov word ptr _gfx_mono_bios_mode, 11h
	jmp short L00A1
_gfx_mono_init_ega480_mono	endp

; Selects the EGA monochrome BIOS mode from equipment state, then initializes the 640?350 raster
; layout and callbacks. The recorded static call path contains no S/R draw or SaveRec write.
_gfx_mono_init_ega350_mono	proc	far
	push bp
	mov bp, sp
	sub sp, 6
	push ds
	push es
	push si
	push di
	xor ax, ax
	mov es, ax
	cmp byte ptr es:[463h], 0D4h
	je L0098
	mov ax, 0Fh
	jmp short L009B
L0098:
	mov ax, 10h
L009B:
	mov word ptr _gfx_mono_bios_mode, ax
	mov cx, 15Eh
L00A1:
	mov word ptr _gfx_screen_height_pixels, cx
	mov word ptr _gfx_screen_width_pixels, 280h
	xor ax, ax
	mov di, OFFSET DGROUP:_gfx_screen_row_offsets
	mov es, word ptr _gfx_screen_bitmap_segment
L00B4:
	stosw
	add ax, 50h
	loop L00B4
	les si, dword ptr _gfx_mono_dispatch_pointer
	call far ptr _gfx_install_driver_callbacks
	lea bx, _gfx_copy_screen_rect_hook
	mov ax, 0F83h
	mov word ptr [bx], ax
	xor ax, ax
	mov es, ax
	mov al, byte ptr es:[449h]
	mov word ptr _gfx_screen_bitmap_offset, ax
	push word ptr _gfx_mono_bios_mode
	call far ptr _gfx_video_bios_ax
	pop ax
	call near ptr _gfx_mono_reset_gc
	mov al, 1
	mov dx, 3CEh
	out dx, al
	inc dx
	mov al, 0
	out dx, al
	mov al, 4
	mov dx, 3CEh
	out dx, al
	inc dx
	mov al, 1
	out dx, al
	mov al, 2
	mov dx, 3C4h
	out dx, al
	inc dx
	mov al, 0Fh
	out dx, al
	pop di
	pop si
	pop es
	pop ds
	mov sp, bp
	pop bp
	retf
_gfx_mono_init_ega350_mono	endp

; Initializes Hercules graphics memory addressing, screen row offsets and monochrome drawing
; callbacks. The recorded static call path contains no S/R draw or SaveRec write.
_gfx_mono_init_hercules	proc	far
	push bp
	mov bp, sp
	sub sp, 2
	push ds
	push es
	push si
	push di
	mov word ptr _gfx_video_segment, 0B000h
	mov cx, 15Ch
	mov word ptr _gfx_screen_height_pixels, cx
	mov word ptr _gfx_screen_width_pixels, 2D0h
	xor ax, ax
	mov di, OFFSET DGROUP:_gfx_screen_row_offsets
	mov es, word ptr _gfx_screen_bitmap_segment
L0130:
	stosw
	add ax, 2000h
	jns L0139
	add ax, 805Ah
L0139:
	loop L0130
	les si, dword ptr _gfx_mono_dispatch_pointer
	call far ptr _gfx_install_driver_callbacks
	lea bx, _gfx_copy_screen_rect_hook
	mov ax, 109Dh
	mov word ptr [bx], ax
	xor ax, ax
	mov es, ax
	mov al, byte ptr es:[449h]
	mov word ptr _gfx_screen_bitmap_offset, ax
	call far ptr _gfx_mono_set_hercules_graphics
	xor ax, ax
	pop di
	pop si
	pop es
	pop ds
	mov sp, bp
	pop bp
	retf
_gfx_mono_init_hercules	endp

; Stores the foreground and background attributes used by subsequent driver drawing calls. The
; recorded static call path contains no S/R draw or SaveRec write.
_gfx_mono_gsetattrib	proc	far
	push bp
	mov bp, sp
	mov ax, word ptr [bp+0Ah]
	mov ah, al
	mov bx, word ptr _gfx_fill_pattern
	and ax, 70F0h
	mov word ptr _gfx_fill_pattern, ax
	mov word ptr __foreColor, ax
	mov cx, word ptr [bp+8]
	mov word ptr _gfx_background_colour, cx
	xor bx, ax
	test bx, 80h
	je L0198
	test ax, 80h
	jne L0195
	call near ptr L0B9D
	jmp short L0198
L0195:
	call near ptr L0B80
L0198:
	pop bp
	retf
_gfx_mono_gsetattrib	endp

; Selects the monochrome one-bit driver?s small fixed-font metrics and glyph table. The recorded
; static call path contains no S/R draw or SaveRec write.
_gfx_mono_select_small_font	proc	far
	mov byte ptr _gfx_font_height_pixels, 8
	les bx, dword ptr _gfx_primary_font_offset
	mov word ptr _gfx_active_font_offset, bx
	mov word ptr _gfx_active_font_segment, es
	mov word ptr _gfx_font_glyph_stride, 8
	retf
_gfx_mono_select_small_font	endp

; Selects the monochrome one-bit driver?s large fixed-font metrics and glyph table. The recorded
; static call path contains no S/R draw or SaveRec write.
_gfx_mono_select_big_font	proc	far
	mov byte ptr _gfx_font_height_pixels, 0Eh
	les bx, dword ptr _gfx_secondary_font
	mov word ptr _gfx_active_font_offset, bx
	mov word ptr _gfx_active_font_segment, es
	mov word ptr _gfx_font_glyph_stride, 0Eh
	retf
_gfx_mono_select_big_font	endp

; Fills a monochrome one-bit screen rectangle with its dither pattern using the current foreground
; and background attributes. The recorded static call path contains no S/R draw or SaveRec write.
_gfx_mono_dither_box	proc	far
	push bp
	mov bp, sp
	inc byte ptr _gfx_cursor_draw_lock
	test byte ptr _cursor_update_lock, 0FFh
	jne L0201
	mov ax, word ptr [bp+8]
	mov dx, word ptr [bp+0Ch]
	cmp ax, word ptr _cursor_drawn_bottom
	jg L0201
	cmp dx, word ptr _cursor_drawn_top
	jl L0201
	mov ax, word ptr [bp+6]
	mov dx, word ptr [bp+0Ah]
	cmp ax, word ptr _cursor_drawn_right
	jg L0201
	cmp dx, word ptr _cursor_drawn_left
	jl L0201
	call far ptr _mouse_hide_cursor
L0201:
	call near ptr L0BBA
	push word ptr [bp+0Eh]
	push word ptr [bp+0Ch]
	push word ptr [bp+0Ah]
	push word ptr [bp+8]
	push word ptr [bp+6]
	call far ptr _gfx_mono_fill_or_pattern_box
	add sp, 0Ah
	call near ptr L0BCB
	test byte ptr _cursor_update_lock, 0FFh
	jne L0246
	test byte ptr _cursor_show_level, 0FFh
	je L023A
	test byte ptr _cursor_drawn_flag, 0FFh
	je L0246
	call far ptr _mouse_refresh_cursor
	jmp short L0246
L023A:
	test byte ptr _kbd_pointer_suppressed, 0FFh
	jne L0246
	call far ptr _mouse_show_cursor
L0246:
	dec byte ptr _gfx_cursor_draw_lock
	pop bp
	retf
_gfx_mono_dither_box	endp

; Fills a monochrome rectangle using the current graphics attributes, choosing solid or patterned
; output from the selected fill state. The recorded static call path contains no S/R draw or
; SaveRec write.
_gfx_mono_fill_or_pattern_box	proc	far
	mov ax, word ptr _clip_active_list_segment
	and ax, ax
	je L0264
	mov ax, S01A_TEXT
	push ax
	mov ax, OFFSET L0264
	push ax
	call far ptr _clip_dispatch_rect
	add sp, 4
	retf
L0264:
	push bp
	mov bp, sp
	sub sp, 8
	push si
	push di
	inc byte ptr _gfx_cursor_draw_lock
	test byte ptr _cursor_update_lock, 0FFh
	jne L02A0
	mov ax, word ptr [bp+8]
	mov dx, word ptr [bp+0Ch]
	cmp ax, word ptr _cursor_drawn_bottom
	jg L02A0
	cmp dx, word ptr _cursor_drawn_top
	jl L02A0
	mov ax, word ptr [bp+6]
	mov dx, word ptr [bp+0Ah]
	cmp ax, word ptr _cursor_drawn_right
	jg L02A0
	cmp dx, word ptr _cursor_drawn_left
	jl L02A0
	call far ptr _mouse_hide_cursor
L02A0:
	mov ax, word ptr [bp+6]
	cmp ax, word ptr [bp+0Ah]
	jb L02AE
	xchg word ptr [bp+0Ah], ax
	xchg word ptr [bp+6], ax
L02AE:
	mov ax, word ptr [bp+8]
	cmp ax, word ptr [bp+0Ch]
	jb L02BC
	xchg word ptr [bp+0Ch], ax
	xchg word ptr [bp+8], ax
L02BC:
	mov es, word ptr _gfx_video_segment
	mov ax, word ptr [bp+8]
	mov si, word ptr [bp+0Eh]
	and si, 70h
	mov bx, ax
	and bx, 3
	shl bx, 1
	add si, bx
	mov word ptr [bp-2], si
	mov cx, word ptr [bp+0Ch]
	sub cx, ax
	jle L030E
	mov word ptr [bp+8], cx
	mov di, ax
	add di, di
	mov word ptr [bp-6], di
	mov ax, word ptr [bp+6]
	mov cl, al
	and cl, 7
	sar ax, 1
	sar ax, 1
	sar ax, 1
	mov dh, al
	mov word ptr [bp-8], ax
	mov ax, word ptr [bp+0Ah]
	dec ax
	mov bl, al
	and bl, 7
	sar ax, 1
	sar ax, 1
	sar ax, 1
	mov bh, al
	sub bh, dh
	jge L0311
L030E:
	jmp near ptr L03E2
L0311:
	inc bh
	mov si, di
	and cl, cl
	je L0365
	xor ch, ch
	mov si, cx
	mov dl, byte ptr [si+_gfx_left_edge_masks]
	dec bh
	jne L032E
	mov si, bx
	and dl, byte ptr [si+_gfx_right_edge_masks]
	jmp near ptr L03B3
L032E:
	mov dh, dl
	not dh
	push di
	mov cx, word ptr [bp+8]
	mov si, word ptr [bp-2]
L0339:
	push di
	mov di, word ptr [di+_gfx_screen_row_offsets]
	add di, word ptr [bp-8]
	mov ah, byte ptr es:[di]
	mov al, byte ptr [si+_gfx_mono_fill_patterns]
L0348:
	and al, al
	and ah, dh
	and al, dl
	or al, ah
	mov byte ptr es:[di], al
	pop di
	inc di
	inc di
	add si, 2
	and si, -9
	loop L0339
	mov si, word ptr [bp-2]
	pop di
	inc word ptr [bp-8]
L0365:
	cmp bl, 7
	je L036E
	dec bh
	je L03A7
L036E:
	xor ch, ch
	push di
	mov ax, word ptr [bp+8]
	mov word ptr [bp-4], ax
	mov si, word ptr [bp-2]
L037A:
	push di
	assume ss:DGROUP
	mov di, word ptr ss:[di+_gfx_screen_row_offsets]
	assume ss:nothing
	add di, word ptr [bp-8]
	mov cl, bh
	mov dl, byte ptr [si+_gfx_mono_fill_patterns]
L0389:
	mov al, dl
	mov ah, byte ptr es:[di]
L038E:
	and al, al
	stosb
	loop L0389
	pop di
	inc di
	inc di
	add si, 2
	and si, -9
	dec word ptr [bp-4]
	jne L037A
	pop di
	cmp bl, 7
	je L03E2
L03A7:
	mov al, bh
	cbw
	add word ptr [bp-8], ax
	xor bh, bh
	mov dl, byte ptr [bx+_gfx_right_edge_masks]
L03B3:
	mov dh, dl
	not dh
	mov cx, word ptr [bp+8]
	mov si, word ptr [bp-2]
L03BD:
	push di
	mov di, word ptr [di+_gfx_screen_row_offsets]
	add di, word ptr [bp-8]
	mov ah, byte ptr es:[di]
	mov al, byte ptr [si+_gfx_mono_fill_patterns]
L03CC:
	and al, al
	and ah, dh
	and al, dl
	or ah, al
	mov byte ptr es:[di], ah
	pop di
	inc di
	inc di
	add si, 2
	and si, -9
	loop L03BD
L03E2:
	test byte ptr _cursor_update_lock, 0FFh
	jne L040A
	test byte ptr _cursor_show_level, 0FFh
	je L03FE
	test byte ptr _cursor_drawn_flag, 0FFh
	je L040A
	call far ptr _mouse_refresh_cursor
	jmp short L040A
L03FE:
	test byte ptr _kbd_pointer_suppressed, 0FFh
	jne L040A
	call far ptr _mouse_show_cursor
L040A:
	dec byte ptr _gfx_cursor_draw_lock
	pop di
	pop si
	mov sp, bp
	pop bp
	retf
_gfx_mono_fill_or_pattern_box	endp

; Inverts pixels in the supplied monochrome one-bit screen rectangle. The recorded static call
; path contains no S/R draw or SaveRec write.
_gfx_mono_ginvbox	proc	far
	push bp
	mov bp, sp
	call near ptr L0BDC
	mov ax, 40h
	push ax
	push word ptr [bp+0Ch]
	push word ptr [bp+0Ah]
	push word ptr [bp+8]
	push word ptr [bp+6]
	call far ptr _gfx_mono_fill_or_pattern_box
	add sp, 0Ah
	call near ptr L0BCB
	pop bp
	retf
_gfx_mono_ginvbox	endp

; Returns the number of driver-format bytes required to capture the requested screen rectangle.
; The recorded static call path contains no S/R draw or SaveRec write.
_gfx_mono_picture_size	proc	far
	push bp
	mov bp, sp
	call near ptr L0444
	xor dx, dx
	add ax, 4
	pop bp
	retf
L0444:
	mov cl, 3
	mov ax, word ptr [bp+0Ah]
	dec ax
	sar ax, cl
	mov bx, word ptr [bp+6]
	sar bx, cl
	sub ax, bx
	inc ax
	mov bx, word ptr [bp+0Ch]
	sub bx, word ptr [bp+8]
	mul bx
	retn
_gfx_mono_picture_size	endp

; Copies the requested screen rectangle into a caller-provided driver-format bitmap buffer. The
; recorded static call path contains no S/R draw or SaveRec write.
_gfx_mono_capture_box	proc	far
	push bp
	mov bp, sp
	sub sp, 2
	push si
	push di
	push ds
	inc byte ptr _gfx_cursor_draw_lock
	test byte ptr _cursor_update_lock, 0FFh
	jne L049A
	mov ax, word ptr [bp+8]
	mov dx, word ptr [bp+0Ch]
	cmp ax, word ptr _cursor_drawn_bottom
	jg L049A
	cmp dx, word ptr _cursor_drawn_top
	jl L049A
	mov ax, word ptr [bp+6]
	mov dx, word ptr [bp+0Ah]
	cmp ax, word ptr _cursor_drawn_right
	jg L049A
	cmp dx, word ptr _cursor_drawn_left
	jl L049A
	call far ptr _mouse_hide_cursor
L049A:
	les di, dword ptr [bp+0Eh]
	mov si, word ptr [bp+8]
	add si, si
	mov dx, bx
	mov cl, 3
	mov ax, word ptr [bp+6]
	sar ax, cl
	mov word ptr [bp-2], ax
	mov bx, ax
	mov ax, word ptr [bp+0Ah]
	dec ax
	sar ax, cl
	sub ax, bx
	inc ax
	push ax
	shl ax, cl
	stosw
	pop ax
	mov dx, word ptr [bp+0Ch]
	sub dx, word ptr [bp+8]
	mov word ptr es:[di], dx
	add di, 2
	mov ds, word ptr _gfx_video_segment
	xor ch, ch
	mov bx, si
L04D2:
	assume ss:DGROUP
	mov si, word ptr ss:[bx+_gfx_screen_row_offsets]
	assume ss:nothing
	add si, word ptr [bp-2]
	mov cl, al
	rep movsb
	inc bx
	inc bx
	dec dx
	jne L04D2
	pop ds
	test byte ptr _cursor_update_lock, 0FFh
	jne L050C
	test byte ptr _cursor_show_level, 0FFh
	je L0500
	test byte ptr _cursor_drawn_flag, 0FFh
	je L050C
	call far ptr _mouse_refresh_cursor
	jmp short L050C
L0500:
	test byte ptr _kbd_pointer_suppressed, 0FFh
	jne L050C
	call far ptr _mouse_show_cursor
L050C:
	dec byte ptr _gfx_cursor_draw_lock
	pop di
	pop si
	mov sp, bp
	pop bp
	retf
_gfx_mono_capture_box	endp

; Dispatches an image draw through the active driver?s image format and clipping state. The
; recorded static call path contains no S/R draw or SaveRec write.
_gfx_mono_gputimgs	proc	far
	mov ax, word ptr _clip_active_list_segment
	and ax, ax
	je _gfx_mono_put_image_raw
	call far ptr _clip_blit_mono_indexed
	retf
_gfx_mono_gputimgs	endp

; Transfers image pixels from the caller?s bitmap to the driver screen using its native pixel
; layout. The recorded static call path contains no S/R draw or SaveRec write.
_gfx_mono_put_image_raw	proc	far
	push bp
	mov bp, sp
	sub sp, 4
	push si
	push di
	push ds
	inc byte ptr _gfx_cursor_draw_lock
	test byte ptr _cursor_update_lock, 0FFh
	jne L056C
	mov ax, word ptr [bp+8]
	mov dx, word ptr [bp+10h]
	add dx, ax
	cmp ax, word ptr _cursor_drawn_bottom
	jg L056C
	cmp dx, word ptr _cursor_drawn_top
	jl L056C
	mov ax, word ptr [bp+6]
	mov dx, word ptr [bp+0Eh]
	add dx, ax
	sub dx, word ptr _gfx_clip_right_pixels
	add ax, word ptr _gfx_clip_left_pixels
	cmp ax, word ptr _cursor_drawn_right
	jg L056C
	cmp dx, word ptr _cursor_drawn_left
	jl L056C
	call far ptr _mouse_hide_cursor
L056C:
	mov di, word ptr [bp+8]
	add di, di
	mov dx, bx
	mov cl, 3
	mov ax, word ptr [bp+6]
	test ax, 7
	je L0580
	jmp L05F4
L0580:
	sar ax, cl
	mov word ptr [bp-4], ax
	call near ptr _gfx_mono_prepare_bitmap_row
	mov bx, word ptr [bp+8]
	and bx, 3
	shl bx, 1
	assume ss:DGROUP
	add bl, byte ptr ss:_gfx_fill_pattern_offset
	assume ss:nothing
	mov dx, word ptr [bp+10h]
	mov word ptr [bp-2], dx
L059B:
	push di
	push bx
	assume ss:DGROUP
	mov di, word ptr ss:[di+_gfx_screen_row_offsets]
	assume ss:nothing
	add di, word ptr [bp-4]
	assume ss:DGROUP
	mov bh, byte ptr ss:[bx+_gfx_mono_fill_patterns]
	assume ss:nothing
	assume ss:DGROUP
	mov byte ptr ss:_gfx_mono_row_pattern_scratch, bh
	assume ss:nothing
	call near ptr L062E
	pop bx
	inc bx
	inc bx
	and bx, 0F7h
	pop di
	inc di
	inc di
	dec word ptr [bp-2]
	jne L059B
L05C1:
	pop ds
	test byte ptr _cursor_update_lock, 0FFh
	jne L05EA
	test byte ptr _cursor_show_level, 0FFh
	je L05DE
	test byte ptr _cursor_drawn_flag, 0FFh
	je L05EA
	call far ptr _mouse_refresh_cursor
	jmp short L05EA
L05DE:
	test byte ptr _kbd_pointer_suppressed, 0FFh
	jne L05EA
	call far ptr _mouse_show_cursor
L05EA:
	dec byte ptr _gfx_cursor_draw_lock
	pop di
	pop si
	mov sp, bp
	pop bp
	retf
L05F4:
	sar ax, cl
	mov word ptr [bp-4], ax
	call near ptr _gfx_mono_prepare_bitmap_row
	mov bx, word ptr [bp+8]
	and bx, 3
	shl bx, 1
	assume ss:DGROUP
	add bl, byte ptr ss:_gfx_fill_pattern_offset
	assume ss:nothing
	mov dx, word ptr [bp+10h]
	mov word ptr [bp-2], dx
L060F:
	push di
	push bx
	assume ss:DGROUP
	mov di, word ptr ss:[di+_gfx_screen_row_offsets]
	assume ss:nothing
	add di, word ptr [bp-4]
	call near ptr _gfx_mono_shift_mono_image_row
	pop bx
	add bx, 2
	and bx, 0F7h
	pop di
	inc di
	inc di
	dec word ptr [bp-2]
	jne L060F
	jmp L05C1
L062E:
	assume ss:DGROUP
	add si, word ptr ss:_gfx_blit_leading_byte_carry
	assume ss:nothing
	assume ss:DGROUP
	mov bl, byte ptr ss:_gfx_mono_blit_span_bytes
	assume ss:nothing
	assume ss:DGROUP
	mov bh, byte ptr ss:_gfx_mono_row_pattern_scratch
	assume ss:nothing
	cmp bl, 1
	je L067E
	mov cl, bl
	assume ss:DGROUP
	mov ch, byte ptr ss:_gfx_blit_left_edge_mask
	assume ss:nothing
	and ch, ch
	js L0662
	lodsb
L064E:
	and al, al
	mov ah, byte ptr es:[di]
L0653:
	and al, al
	mov dh, ch
	not dh
	and ah, dh
	and al, ch
	or al, ah
	stosb
	dec cl
L0662:
	xor ch, ch
	assume ss:DGROUP
	mov bl, byte ptr ss:_gfx_blit_right_edge_mask
	assume ss:nothing
	test bl, 1
	je L0677
L066E:
	lodsb
L066F:
	and al, al
	mov ah, byte ptr es:[di]
L0674:
	and al, al
	stosb
L0677:
	loop L066E
	test bl, 1
	jne L0696
L067E:
	assume ss:DGROUP
	mov bl, byte ptr ss:_gfx_blit_right_edge_mask
	assume ss:nothing
	lodsb
L0684:
	and al, al
	mov ah, byte ptr es:[di]
L0689:
	and al, al
	mov dh, bl
	not dh
	and ah, dh
	and al, bl
	or al, ah
	stosb
L0696:
	assume ss:DGROUP
	add si, word ptr ss:_gfx_blit_row_skip_bytes
	assume ss:nothing
	retn
_gfx_mono_put_image_raw	endp

; Shifts a monochrome image row to the requested pixel alignment for display. The recorded static
; call path contains no S/R draw or SaveRec write.
_gfx_mono_shift_mono_image_row	proc	far
	push bp
	mov bp, sp
	sub sp, 5Ch
	push ax
	assume ss:DGROUP
	mov cl, byte ptr ss:_gfx_blit_bit_shift
	assume ss:nothing
	assume ss:DGROUP
	mov ch, byte ptr ss:_gfx_blit_source_row_bytes
	assume ss:nothing
	xor dh, dh
	lea bx, [bp-5Ch]
L06B2:
	lodsb
	mov ah, al
	xor al, al
	shr ax, cl
	or ah, dh
	mov byte ptr ss:[bx], ah
	inc bx
	mov dh, al
	dec ch
	jne L06B2
	mov byte ptr ss:[bx], dh
	pop ax
	push si
	lea si, [bp-5Ch]
	assume ss:DGROUP
	add si, word ptr ss:_gfx_blit_leading_byte_carry
	assume ss:nothing
	assume ss:DGROUP
	mov cl, byte ptr ss:_gfx_mono_blit_span_bytes
	assume ss:nothing
	cmp cl, 1
	je L071C
	xor ch, ch
	assume ss:DGROUP
	mov bl, byte ptr ss:_gfx_blit_left_edge_mask
	assume ss:nothing
	and bl, bl
	js L06FF
	mov al, byte ptr ss:[si]
	inc si
L06EB:
	and al, al
	mov ah, byte ptr es:[di]
L06F0:
	and al, al
	mov dh, bl
	not dh
	and ah, dh
	and al, bl
	or al, ah
	stosb
	dec cl
L06FF:
	assume ss:DGROUP
	mov bl, byte ptr ss:_gfx_blit_right_edge_mask
	assume ss:nothing
	test bl, 1
	je L0715
L0709:
	mov al, byte ptr ss:[si]
	inc si
L070D:
	and al, al
	mov ah, byte ptr es:[di]
L0712:
	and al, al
	stosb
L0715:
	loop L0709
	test bl, 1
	jne L0737
L071C:
	assume ss:DGROUP
	mov bl, byte ptr ss:_gfx_blit_right_edge_mask
	assume ss:nothing
	mov al, byte ptr ss:[si]
	inc si
L0725:
	and al, al
	mov ah, byte ptr es:[di]
L072A:
	and al, al
	mov dh, bl
	not dh
	and ah, dh
	and al, bl
	or al, ah
	stosb
L0737:
	pop si
	mov sp, bp
	pop bp
	retn
_gfx_mono_shift_mono_image_row	endp

; Dispatches a picture draw using the active driver?s picture format and clipping state. The
; recorded static call path contains no S/R draw or SaveRec write.
_gfx_mono_gputpics	proc	far
	mov ax, word ptr _clip_active_list_segment
	and ax, ax
	je _gfx_mono_put_picture_raw
	call far ptr _clip_blit_planar
	retf
_gfx_mono_gputpics	endp

; Transfers picture pixels from the caller?s bitmap to the driver screen using its native pixel
; layout. The recorded static call path contains no S/R draw or SaveRec write.
_gfx_mono_put_picture_raw	proc	far
	push bp
	mov bp, sp
	sub sp, 4
	push si
	push di
	push ds
	inc byte ptr _gfx_cursor_draw_lock
	test byte ptr _cursor_update_lock, 0FFh
	jne L0792
	mov ax, word ptr [bp+8]
	mov dx, word ptr [bp+10h]
	add dx, ax
	cmp ax, word ptr _cursor_drawn_bottom
	jg L0792
	cmp dx, word ptr _cursor_drawn_top
	jl L0792
	mov ax, word ptr [bp+6]
	mov dx, word ptr [bp+0Eh]
	add dx, ax
	sub dx, word ptr _gfx_clip_right_pixels
	add ax, word ptr _gfx_clip_left_pixels
	cmp ax, word ptr _cursor_drawn_right
	jg L0792
	cmp dx, word ptr _cursor_drawn_left
	jl L0792
	call far ptr _mouse_hide_cursor
L0792:
	mov bx, word ptr [bp+8]
	add bx, bx
	mov di, bx
	mov cl, 3
	mov ax, word ptr [bp+6]
	test ax, 7
	je L07A6
	jmp L0819
L07A6:
	sar ax, cl
	mov word ptr [bp-4], ax
	call near ptr _gfx_mono_prepare_bitmap_row
	mov dx, word ptr [bp+10h]
	mov word ptr [bp-2], dx
	assume ss:DGROUP
	cmp byte ptr ss:_gfx_raster_operation, 0
	assume ss:nothing
	je L0803
L07BC:
	push di
	assume ss:DGROUP
	mov di, word ptr ss:[di+_gfx_screen_row_offsets]
	assume ss:nothing
	add di, word ptr [bp-4]
	call near ptr _gfx_mono_blit_row_rop
	pop di
	inc di
	inc di
	dec word ptr [bp-2]
	jne L07BC
L07D0:
	pop ds
	test byte ptr _cursor_update_lock, 0FFh
	jne L07F9
	test byte ptr _cursor_show_level, 0FFh
	je L07ED
	test byte ptr _cursor_drawn_flag, 0FFh
	je L07F9
	call far ptr _mouse_refresh_cursor
	jmp short L07F9
L07ED:
	test byte ptr _kbd_pointer_suppressed, 0FFh
	jne L07F9
	call far ptr _mouse_show_cursor
L07F9:
	dec byte ptr _gfx_cursor_draw_lock
	pop di
	pop si
	mov sp, bp
	pop bp
	retf
L0803:
	push di
	assume ss:DGROUP
	mov di, word ptr ss:[di+_gfx_screen_row_offsets]
	assume ss:nothing
	add di, word ptr [bp-4]
	call near ptr _gfx_mono_blit_row_copy
	pop di
	inc di
	inc di
	dec word ptr [bp-2]
	jne L0803
	jmp L07D0
L0819:
	sar ax, cl
	mov word ptr [bp-4], ax
	call near ptr _gfx_mono_prepare_bitmap_row
	mov dx, word ptr [bp+10h]
	mov word ptr [bp-2], dx
L0827:
	push di
	assume ss:DGROUP
	mov di, word ptr ss:[di+_gfx_screen_row_offsets]
	assume ss:nothing
	add di, word ptr [bp-4]
	call near ptr _gfx_mono_shift_bitmap_row
	pop di
	inc di
	inc di
	dec word ptr [bp-2]
	jne L0827
	jmp L07D0
_gfx_mono_put_picture_raw	endp

; Computes the source and destination row offsets and edge masks for a driver-format bitmap blit.
; The recorded static call path contains no S/R draw or SaveRec write.
_gfx_mono_prepare_bitmap_row	proc	far
	mov cl, 3
	mov ax, word ptr _gfx_clip_left_pixels
	mov bx, word ptr [bp+6]
	mov bh, al
	and bl, 7
	and bh, 7
	add bh, bl
	sar bh, cl
	mov byte ptr _gfx_blit_leading_byte_carry, bh
	sar ax, cl
	push ax
	mov byte ptr _gfx_blit_row_skip_bytes, al
	mov bx, word ptr [bp+6]
	and bx, 7
	mov dx, bx
	mov byte ptr _gfx_blit_bit_shift, bl
	add bx, word ptr _gfx_clip_left_pixels
	and bx, 7
	mov ch, byte ptr [bx+_gfx_left_edge_masks]
	mov byte ptr _gfx_blit_left_edge_mask, ch
	mov ax, word ptr [bp+0Eh]
	mov bx, ax
	add bx, 7
	sar bx, cl
	mov byte ptr _gfx_blit_source_row_bytes, bl
	add ax, dx
	mov bx, ax
	add ax, 7
	shr ax, cl
	mov dl, al
	sub bx, word ptr _gfx_clip_right_pixels
	mov ax, bx
	dec bx
	and bx, 7
	mov ch, byte ptr [bx+_gfx_right_edge_masks]
	mov byte ptr _gfx_blit_right_edge_mask, ch
	add ax, 7
	shr ax, cl
	sub al, byte ptr _gfx_blit_row_skip_bytes
	mov bl, al
	sub dl, al
	mov byte ptr _gfx_blit_row_skip_bytes, dl
	assume ss:DGROUP
	sub bl, byte ptr ss:_gfx_blit_leading_byte_carry
	assume ss:nothing
	cmp bl, 1
	jne L08C8
	mov bh, byte ptr _gfx_blit_left_edge_mask
	and bh, byte ptr _gfx_blit_right_edge_mask
	mov byte ptr _gfx_blit_right_edge_mask, bh
L08C8:
	assume ss:DGROUP
	mov es, word ptr ss:_gfx_video_segment
	assume ss:nothing
	lds si, dword ptr [bp+0Ah]
	assume ss:DGROUP
	mov ax, word ptr ss:_gfx_blit_leading_byte_carry
	assume ss:nothing
	add word ptr [bp-4], ax
	pop ax
	add word ptr [bp-4], ax
	add si, ax
	assume ss:DGROUP
	mov byte ptr ss:_gfx_mono_blit_span_bytes, bl
	assume ss:nothing
	retn
_gfx_mono_prepare_bitmap_row	endp

; Blits one bitmap row using the currently selected raster operation and preserves pixels outside
; the row mask. The recorded static call path contains no S/R draw or SaveRec write.
_gfx_mono_blit_row_rop	proc	far
	assume ss:DGROUP
	add si, word ptr ss:_gfx_blit_leading_byte_carry
	assume ss:nothing
	cmp bl, 1
	je L0925
	mov cl, bl
	assume ss:DGROUP
	mov bh, byte ptr ss:_gfx_blit_left_edge_mask
	assume ss:nothing
	and bh, bh
	js L090B
	mov ah, byte ptr es:[di]
	lodsb
L08FC:
	and al, al
	mov dh, bh
	not dh
	and ah, dh
	and al, bh
	or al, ah
	stosb
	dec cl
L090B:
	xor ch, ch
	assume ss:DGROUP
	mov bh, byte ptr ss:_gfx_blit_right_edge_mask
	assume ss:nothing
	test bh, 1
	je L091E
L0917:
	lodsb
	mov ah, byte ptr es:[di]
L091B:
	and al, al
	stosb
L091E:
	loop L0917
	test bh, 1
	jne L0936
L0925:
	lodsb
	mov ah, byte ptr es:[di]
L0929:
	and al, al
	mov dh, bh
	not dh
	and ah, dh
	and al, bh
	or al, ah
	stosb
L0936:
	assume ss:DGROUP
	add si, word ptr ss:_gfx_blit_row_skip_bytes
	assume ss:nothing
	retn
_gfx_mono_blit_row_rop	endp

; Copies one bitmap row to display memory while preserving pixels outside the row mask. The
; recorded static call path contains no S/R draw or SaveRec write.
_gfx_mono_blit_row_copy	proc	far
	assume ss:DGROUP
	add si, word ptr ss:_gfx_blit_leading_byte_carry
	assume ss:nothing
	cmp bl, 1
	je L0979
	mov cl, bl
	assume ss:DGROUP
	mov bh, byte ptr ss:_gfx_blit_left_edge_mask
	assume ss:nothing
	and bh, bh
	js L0962
	mov ah, byte ptr es:[di]
	lodsb
	mov dh, bh
	not dh
	and ah, dh
	and al, bh
	or al, ah
	stosb
	dec cl
L0962:
	xor ch, ch
	assume ss:DGROUP
	mov bh, byte ptr ss:_gfx_blit_right_edge_mask
	assume ss:nothing
	test bh, 1
	je L0972
L096E:
	rep movsb
	jmp short L0974
L0972:
	loop L096E
L0974:
	test bh, 1
	jne L0988
L0979:
	lodsb
	mov ah, byte ptr es:[di]
	mov dh, bh
	not dh
	and ah, dh
	and al, bh
	or al, ah
	stosb
L0988:
	assume ss:DGROUP
	add si, word ptr ss:_gfx_blit_row_skip_bytes
	assume ss:nothing
	retn
_gfx_mono_blit_row_copy	endp

; Shifts packed bitmap pixels to the requested horizontal destination alignment. The recorded
; static call path contains no S/R draw or SaveRec write.
_gfx_mono_shift_bitmap_row	proc	far
	push bp
	mov bp, sp
	sub sp, 5Ch
	push bx
	push ax
	assume ss:DGROUP
	mov cl, byte ptr ss:_gfx_blit_bit_shift
	assume ss:nothing
	assume ss:DGROUP
	mov ch, byte ptr ss:_gfx_blit_source_row_bytes
	assume ss:nothing
	xor dh, dh
	lea bx, [bp-5Ch]
L09A5:
	lodsb
	mov ah, al
	xor al, al
	shr ax, cl
	or ah, dh
	mov byte ptr ss:[bx], ah
	inc bx
	mov dh, al
	dec ch
	jne L09A5
	mov byte ptr ss:[bx], dh
	pop ax
	pop bx
	push si
	lea si, [bp-5Ch]
	assume ss:DGROUP
	add si, word ptr ss:_gfx_blit_leading_byte_carry
	assume ss:nothing
	cmp bl, 1
	je L0A07
	mov cl, bl
	assume ss:DGROUP
	mov bh, byte ptr ss:_gfx_blit_left_edge_mask
	assume ss:nothing
	and bh, bh
	js L09EC
	mov ah, byte ptr es:[di]
	mov al, byte ptr ss:[si]
	inc si
L09DD:
	and al, al
	mov dh, bh
	not dh
	and ah, dh
	and al, bh
	or al, ah
	stosb
	dec cl
L09EC:
	assume ss:DGROUP
	mov bh, byte ptr ss:_gfx_blit_right_edge_mask
	assume ss:nothing
	test bh, 1
	je L0A00
L09F6:
	mov al, byte ptr ss:[si]
	inc si
	mov ah, byte ptr es:[di]
L09FD:
	and al, al
	stosb
L0A00:
	loop L09F6
	test bh, 1
	jne L0A1B
L0A07:
	mov ah, byte ptr es:[di]
	mov al, byte ptr ss:[si]
	inc si
L0A0E:
	and al, al
	mov dh, bh
	not dh
	and ah, dh
	and al, bh
	or al, ah
	stosb
L0A1B:
	pop si
	mov sp, bp
	pop bp
	retn
_gfx_mono_shift_bitmap_row	endp

; Selects the monochrome one-bit driver?s bitwise-XOR raster operation for subsequent drawing. The
; recorded static call path contains no S/R draw or SaveRec write.
_gfx_mono_set_xor	proc	far
	mov ax, word ptr cs:L0BFB
	mov word ptr cs:L0653, ax
	mov word ptr cs:L0674, ax
	mov word ptr cs:L0689, ax
	mov word ptr cs:L06F0, ax
	mov word ptr cs:L0712, ax
	mov word ptr cs:L072A, ax
	mov word ptr cs:L08FC, ax
	mov word ptr cs:L091B, ax
	mov word ptr cs:L0929, ax
	mov word ptr cs:L09DD, ax
	mov word ptr cs:L09FD, ax
	mov word ptr cs:L0A0E, ax
	mov ax, word ptr cs:L0BFF
	mov word ptr cs:L0D54, ax
	mov ax, word ptr cs:L0C01
	mov word ptr cs:L0D39, ax
	mov word ptr cs:L0D6A, ax
	mov word ptr cs:L0E39, ax
	mov word ptr cs:L0EA7, ax
	mov word ptr cs:L0F03, ax
	mov byte ptr _gfx_raster_operation, 18h
	retf
_gfx_mono_set_xor	endp

; Selects the monochrome one-bit driver?s source-copy raster operation for subsequent drawing. The
; recorded static call path contains no S/R draw or SaveRec write.
_gfx_mono_set_copy	proc	far
	mov ax, word ptr cs:L0BED
	mov word ptr cs:L0653, ax
	mov word ptr cs:L0674, ax
	mov word ptr cs:L0689, ax
	mov word ptr cs:L06F0, ax
	mov word ptr cs:L0712, ax
	mov word ptr cs:L072A, ax
	mov word ptr cs:L08FC, ax
	mov word ptr cs:L091B, ax
	mov word ptr cs:L0929, ax
	mov word ptr cs:L09DD, ax
	mov word ptr cs:L09FD, ax
	mov word ptr cs:L0A0E, ax
	mov word ptr cs:L0D39, ax
	mov word ptr cs:L0D6A, ax
	mov word ptr cs:L0E39, ax
	mov word ptr cs:L0EA7, ax
	mov word ptr cs:L0F03, ax
	mov word ptr cs:L0D54, ax
	mov byte ptr _gfx_raster_operation, 0
	retf
_gfx_mono_set_copy	endp

; Selects the monochrome one-bit driver?s bitwise-AND raster operation for subsequent drawing. The
; recorded static call path contains no S/R draw or SaveRec write.
_gfx_mono_set_and	proc	far
	mov ax, word ptr cs:L0BF1
	mov word ptr cs:L0653, ax
	mov word ptr cs:L0674, ax
	mov word ptr cs:L0689, ax
	mov word ptr cs:L06F0, ax
	mov word ptr cs:L0712, ax
	mov word ptr cs:L072A, ax
	mov word ptr cs:L08FC, ax
	mov word ptr cs:L091B, ax
	mov word ptr cs:L0929, ax
	mov word ptr cs:L09DD, ax
	mov word ptr cs:L09FD, ax
	mov word ptr cs:L0A0E, ax
	mov ax, word ptr cs:L0BF3
	mov word ptr cs:L0D54, ax
	mov ax, word ptr cs:L0BF5
	mov word ptr cs:L0D39, ax
	mov word ptr cs:L0D6A, ax
	mov word ptr cs:L0E39, ax
	mov word ptr cs:L0EA7, ax
	mov word ptr cs:L0F03, ax
	mov byte ptr _gfx_raster_operation, 8
	retf
_gfx_mono_set_and	endp

; Selects the monochrome one-bit driver?s bitwise-OR raster operation for subsequent drawing. The
; recorded static call path contains no S/R draw or SaveRec write.
_gfx_mono_set_or	proc	far
	mov ax, word ptr cs:L0BFD
	mov word ptr cs:L0653, ax
	mov word ptr cs:L0674, ax
	mov word ptr cs:L0689, ax
	mov word ptr cs:L06F0, ax
	mov word ptr cs:L0712, ax
	mov word ptr cs:L072A, ax
	mov word ptr cs:L08FC, ax
	mov word ptr cs:L091B, ax
	mov word ptr cs:L0929, ax
	mov word ptr cs:L09DD, ax
	mov word ptr cs:L09FD, ax
	mov word ptr cs:L0A0E, ax
	mov ax, word ptr cs:L0BF7
	mov word ptr cs:L0D54, ax
	mov ax, word ptr cs:L0BF9
	mov word ptr cs:L0D39, ax
	mov word ptr cs:L0D6A, ax
	mov word ptr cs:L0E39, ax
	mov word ptr cs:L0EA7, ax
	mov word ptr cs:L0F03, ax
	mov byte ptr _gfx_raster_operation, 10h
	retf
L0B80:
	mov ax, word ptr cs:L0BEF
	mov word ptr cs:L064E, ax
	mov word ptr cs:L066F, ax
	mov word ptr cs:L0684, ax
	mov word ptr cs:L06EB, ax
	mov word ptr cs:L070D, ax
	mov word ptr cs:L0725, ax
	retn
L0B9D:
	mov ax, word ptr cs:L0BED
	mov word ptr cs:L064E, ax
	mov word ptr cs:L066F, ax
	mov word ptr cs:L0684, ax
	mov word ptr cs:L06EB, ax
	mov word ptr cs:L070D, ax
	mov word ptr cs:L0725, ax
	retn
L0BBA:
	mov ax, word ptr cs:L0BFD
	mov word ptr cs:L0348, ax
	mov word ptr cs:L038E, ax
	mov word ptr cs:L03CC, ax
	retn
L0BCB:
	mov ax, word ptr cs:L0BED
	mov word ptr cs:L0348, ax
	mov word ptr cs:L038E, ax
	mov word ptr cs:L03CC, ax
	retn
L0BDC:
	mov ax, word ptr cs:L0BFB
	mov word ptr cs:L0348, ax
	mov word ptr cs:L038E, ax
	mov word ptr cs:L03CC, ax
	retn
L0BED:
	and al, al
L0BEF:
	not al
L0BF1:
	and al, ah
L0BF3:
	and al, dh
L0BF5:
	and ah, dl
L0BF7:
	or al, dh
L0BF9:
	or ah, dl
L0BFB:
	xor al, ah
L0BFD:
	or al, ah
L0BFF:
	xor al, dh
L0C01:
	xor ah, dl
	cmp bl, 1
	je L0C3D
	assume ss:DGROUP
	mov ah, byte ptr ss:_gfx_blit_left_edge_mask
	assume ss:nothing
	and ah, ah
	js L0C25
	mov cl, bl
	mov ah, byte ptr es:[di]
	mov dh, bh
	not dh
	and ah, dh
	mov al, byte ptr [si]
	and al, bh
	or al, ah
	stosb
	dec cl
L0C25:
	assume ss:DGROUP
	mov bh, byte ptr ss:_gfx_blit_right_edge_mask
	assume ss:nothing
	test bh, 1
	jne L0C31
	dec cl
L0C31:
	xor ch, ch
L0C33:
	mov al, byte ptr [si]
	stosb
	loop L0C33
	test bh, 1
	jne L0C4D
L0C3D:
	mov ah, byte ptr es:[di]
	mov dh, bh
	not dh
	and ah, dh
	mov al, byte ptr [si]
	and al, bh
	or al, ah
	stosb
L0C4D:
	assume ss:DGROUP
	add si, word ptr ss:_gfx_blit_row_skip_bytes
	assume ss:nothing
	retn
_gfx_mono_set_or	endp

; Selects the raster operation encoded by the supplied graphics operation value. The recorded
; static call path contains no S/R draw or SaveRec write.
_gfx_mono_set_raster_op	proc	far
	push bp
	mov bp, sp
	push cs
	mov ax, word ptr [bp+6]
	cmp al, 10h
	jne L0C63
	call near ptr _gfx_mono_set_or
	jmp short L0C78
L0C63:
	cmp al, 18h
	jne L0C6C
	call near ptr _gfx_mono_set_xor
	jmp short L0C78
L0C6C:
	cmp al, 8
	jne L0C75
	call near ptr _gfx_mono_set_and
	jmp short L0C78
L0C75:
	call near ptr _gfx_mono_set_copy
L0C78:
	pop bp
	retf
_gfx_mono_set_raster_op	endp

; Draws a line between the supplied endpoints through the mode-specific rasterizer. The recorded
; static call path contains no S/R draw or SaveRec write.
_gfx_mono_gline	proc	far
	mov ax, word ptr _clip_active_list_segment
	and ax, ax
	je _gfx_mono_draw_line_raw
	call far ptr _clip_draw_line
	retf
_gfx_mono_gline	endp

; Rasterizes a line directly into the monochrome one-bit driver?s display memory using the current
; raster operation. The recorded static call path contains no S/R draw or SaveRec write.
_gfx_mono_draw_line_raw	proc	far
	push bp
	mov bp, sp
	sub sp, 0Ch
	push si
	push di
	inc byte ptr _gfx_cursor_draw_lock
	test byte ptr _cursor_update_lock, 0FFh
	jne L0CCD
	mov ax, word ptr [bp+8]
	mov dx, word ptr [bp+0Ch]
	cmp ax, dx
	jle L0CA5
	xchg dx, ax
L0CA5:
	cmp ax, word ptr _cursor_drawn_bottom
	jg L0CCD
	cmp dx, word ptr _cursor_drawn_top
	jl L0CCD
	mov ax, word ptr [bp+6]
	mov dx, word ptr [bp+0Ah]
	cmp ax, dx
	jle L0CBC
	xchg dx, ax
L0CBC:
	cmp ax, word ptr _cursor_drawn_right
	jg L0CCD
	cmp dx, word ptr _cursor_drawn_left
	jl L0CCD
	call far ptr _mouse_hide_cursor
L0CCD:
	mov ax, word ptr _gfx_video_segment
	mov es, ax
	mov bx, word ptr [bp+0Eh]
	and bx, 70h
	mov cx, word ptr [bp+8]
	cmp cx, word ptr [bp+0Ch]
	je L0CE3
	jmp near ptr L0D76
L0CE3:
	mov di, cx
	and cx, 3
	shr cx, 1
	add bx, cx
	mov dx, word ptr [bx+_gfx_mono_fill_patterns]
	mov word ptr [bp-0Ah], dx
	add di, di
	mov di, word ptr [di+_gfx_screen_row_offsets]
	mov bx, word ptr [bp+6]
	mov cx, word ptr [bp+0Ah]
	cmp bx, cx
	jle L0D05
	xchg cx, bx
L0D05:
	mov si, bx
	and si, 7
	mov al, byte ptr [si+_gfx_left_edge_masks]
	mov si, cx
	and si, 7
	mov ah, byte ptr [si+_gfx_right_edge_masks]
	sar cx, 1
	sar cx, 1
	sar cx, 1
	sar bx, 1
	sar bx, 1
	sar bx, 1
	add di, bx
	sub cx, bx
	jne L0D2D
	and ah, al
	jmp short L0D5E
L0D2D:
	mov dh, al
	not dh
	mov dl, byte ptr es:[di]
	mov bh, ah
	mov ah, byte ptr [bp-0Ah]
L0D39:
	and al, al
	and dl, dh
	and al, ah
	or al, dl
	stosb
	mov ah, bh
	cmp ah, 0FFh
	je L0D4C
	dec cx
	je L0D5E
L0D4C:
	mov ah, byte ptr [bp-0Ah]
L0D4F:
	mov al, ah
	mov dh, byte ptr es:[di]
L0D54:
	and al, al
	stosb
	loop L0D4F
	cmp ah, 0FFh
	je L0D73
L0D5E:
	mov dh, ah
	not dh
	mov dl, byte ptr es:[di]
	mov al, ah
	mov ah, byte ptr [bp-0Ah]
L0D6A:
	and al, al
	and dl, dh
	and al, ah
	or al, dl
	stosb
L0D73:
	jmp L0DE5
L0D76:
	mov word ptr [bp+0Eh], bx
	mov word ptr [bp-8], 1
	mov dx, word ptr [bp+0Ch]
	mov ax, word ptr [bp+0Ah]
	mov di, ax
	mov bx, word ptr [bp+6]
	sub ax, bx
	jge L0D96
	mov bx, di
	xchg dx, cx
	neg ax
	mov word ptr [bp+6], bx
L0D96:
	mov word ptr [bp+8], ax
	sub dx, cx
	jge L0DA2
	neg word ptr [bp-8]
	neg dx
L0DA2:
	mov word ptr [bp+0Ch], dx
	mov si, bx
	and bx, 7
	mov al, byte ptr [bx+_gfx_pixel_bit_masks]
	sar si, 1
	sar si, 1
	sar si, 1
	mov word ptr [bp-2], cx
	and cx, 3
	shl cx, 1
	mov bx, word ptr [bp+0Eh]
	add bx, cx
	mov bl, byte ptr [bx+_gfx_mono_fill_patterns]
	mov byte ptr [bp-0Ch], bl
	mov bx, word ptr [bp-2]
	add bx, bx
	mov bx, word ptr [bx+_gfx_screen_row_offsets]
	mov cx, 0
	mov dx, word ptr [bp+8]
	cmp dx, word ptr [bp+0Ch]
	jl L0DE2
	call near ptr L0E17
	jmp L0DE5
L0DE2:
	call near ptr L0E81
L0DE5:
	test byte ptr _cursor_update_lock, 0FFh
	jne L0E0D
	test byte ptr _cursor_show_level, 0FFh
	je L0E01
	test byte ptr _cursor_drawn_flag, 0FFh
	je L0E0D
	call far ptr _mouse_refresh_cursor
	jmp short L0E0D
L0E01:
	test byte ptr _kbd_pointer_suppressed, 0FFh
	jne L0E0D
	call far ptr _mouse_show_cursor
L0E0D:
	dec byte ptr _gfx_cursor_draw_lock
	pop di
	pop si
	mov sp, bp
	pop bp
	retf
L0E17:
	cmp si, 50h
	jge L0E80
	mov di, word ptr [bp+0Ch]
	mov dx, word ptr [bp+8]
	mov word ptr [bp-4], dx
	shr dx, 1
	mov word ptr [bp-6], dx
	mov dh, al
	not dh
	cmp si, 0
	jl L0E44
L0E33:
	mov ah, byte ptr [bp-0Ch]
	mov dl, byte ptr es:[bx+si]
L0E39:
	and al, al
	and ah, al
	and dl, dh
	or dl, ah
	mov byte ptr es:[bx+si], dl
L0E44:
	ror dh, 1
	ror al, 1
	jae L0E50
	inc si
	cmp si, 50h
	je L0E80
L0E50:
	add cx, di
	cmp cx, word ptr [bp-6]
	jle L0E7B
	sub cx, word ptr [bp+8]
	mov bx, word ptr [bp-2]
	add bx, word ptr [bp-8]
	mov word ptr [bp-2], bx
	and bx, 3
	add bx, bx
	add bx, word ptr [bp+0Eh]
	mov bl, byte ptr [bx+_gfx_mono_fill_patterns]
	mov byte ptr [bp-0Ch], bl
	mov bx, word ptr [bp-2]
	add bx, bx
	mov bx, word ptr [bx+_gfx_screen_row_offsets]
L0E7B:
	dec word ptr [bp-4]
	jge L0E33
L0E80:
	retn
L0E81:
	cmp si, 50h
	jge L0EEE
	mov di, word ptr [bp+8]
	or di, di
	je L0EEF
	mov dx, word ptr [bp+0Ch]
	mov word ptr [bp-4], dx
	shr dx, 1
	mov word ptr [bp-6], dx
	mov dh, al
	not dh
L0E9C:
	cmp si, 0
	jl L0EB2
	mov dl, byte ptr es:[bx+si]
	mov ah, byte ptr [bp-0Ch]
L0EA7:
	and al, al
	and dl, dh
	and ah, al
	or ah, dl
	mov byte ptr es:[bx+si], ah
L0EB2:
	mov bx, word ptr [bp-2]
	add bx, word ptr [bp-8]
	mov word ptr [bp-2], bx
	add bx, bx
	and bx, 6
	add bx, word ptr [bp+0Eh]
	mov bl, byte ptr [bx+_gfx_mono_fill_patterns]
	mov byte ptr [bp-0Ch], bl
	mov bx, word ptr [bp-2]
	add bx, bx
	mov bx, word ptr [bx+_gfx_screen_row_offsets]
	add cx, di
	cmp cx, word ptr [bp-6]
	jle L0EE9
	sub cx, word ptr [bp+0Ch]
	ror dh, 1
	ror al, 1
	jae L0EE9
	inc si
	cmp si, 50h
	je L0EEE
L0EE9:
	dec word ptr [bp-4]
	jge L0E9C
L0EEE:
	retn
L0EEF:
	cmp si, 0
	jl L0EEE
	mov cx, word ptr [bp+0Ch]
	mov dh, al
	not dh
L0EFB:
	add bx, si
	mov dl, byte ptr es:[bx]
	mov ah, byte ptr [bp-0Ch]
L0F03:
	and al, al
	and dl, dh
	and ah, al
	or ah, dl
	mov byte ptr es:[bx], ah
	mov bx, word ptr [bp-2]
	add bx, word ptr [bp-8]
	mov word ptr [bp-2], bx
	and bx, 3
	add bx, bx
	add bx, word ptr [bp+0Eh]
	mov bl, byte ptr [bx+_gfx_mono_fill_patterns]
	mov byte ptr [bp-0Ch], bl
	mov bx, word ptr [bp-2]
	add bx, bx
	mov bx, word ptr [bx+_gfx_screen_row_offsets]
	dec cx
	jge L0EFB
	retn
_gfx_mono_draw_line_raw	endp

; Restores the display adapter?s graphics-controller registers to the monochrome one-bit driver?s
; drawing defaults. The recorded static call path contains no S/R draw or SaveRec write.
_gfx_mono_reset_gc	proc	far
	mov al, 5
	mov dx, 3CEh
	out dx, al
	inc dx
	mov al, 0
	out dx, al
	mov al, 1
	mov dx, 3CEh
	out dx, al
	inc dx
	mov al, 0Fh
	out dx, al
	mov al, 2
	mov dx, 3C4h
	out dx, al
	inc dx
	mov al, 0Fh
	out dx, al
	mov al, 8
	mov dx, 3CEh
	out dx, al
	inc dx
	mov al, 0FFh
	out dx, al
	mov al, 3
	mov dx, 3CEh
	out dx, al
	inc dx
	mov al, 0
	out dx, al
	retn
_gfx_mono_reset_gc	endp

; Returns without drawing a tile; this driver?s tile callback is intentionally empty. The recorded
; static call path contains no S/R draw or SaveRec write.
_gfx_mono_tile_noop	proc	far
	push bp
	mov bp, sp
	push si
	push di
	pop di
	pop si
	pop bp
	retf
_gfx_mono_tile_noop	endp

; Returns without work from a reserved driver callback slot. The recorded static call path
; contains no S/R draw or SaveRec write.
_gfx_mono_reserved_noop	proc	far
	push bp
	mov bp, sp
	push si
	push di
	pop di
	pop si
	pop bp
	retf
_gfx_mono_reserved_noop	endp

; Returns the adapter to the BIOS text mode selected by this driver. The recorded static call path
; contains no S/R draw or SaveRec write.
_gfx_mono_restore_text_mode	proc	far
	push word ptr _gfx_screen_bitmap_offset
	call far ptr _gfx_video_bios_ax
	pop ax
	retf
_gfx_mono_restore_text_mode	endp

; Copies a linearly addressed display rectangle to another position in monochrome video memory.
; The recorded static call path contains no S/R draw or SaveRec write.
_gfx_mono_move_linear_box	proc	far
	push bp
	mov bp, sp
	push si
	push di
	push ds
	inc byte ptr _gfx_cursor_draw_lock
	test byte ptr _cursor_update_lock, 0FFh
	jne L0FC0
	mov ax, word ptr [bp+8]
	mov dx, word ptr [bp+0Ch]
	cmp ax, word ptr _cursor_drawn_bottom
	jg L0FC0
	cmp dx, word ptr _cursor_drawn_top
	jl L0FC0
	mov ax, word ptr [bp+6]
	mov dx, word ptr [bp+0Ah]
	cmp ax, word ptr _cursor_drawn_right
	jg L0FC0
	cmp dx, word ptr _cursor_drawn_left
	jl L0FC0
	call far ptr _mouse_hide_cursor
	jmp L0FF3
L0FC0:
	mov ax, word ptr [bp+0Eh]
	mov dx, ax
	add dx, word ptr [bp+0Ah]
	sub dx, word ptr [bp+6]
	cmp ax, word ptr _cursor_drawn_right
	jg L0FF3
	cmp dx, word ptr _cursor_drawn_left
	jl L0FF3
	mov ax, word ptr [bp+10h]
	mov dx, ax
	add dx, word ptr [bp+0Ch]
	sub dx, word ptr [bp+8]
	cmp ax, word ptr _cursor_drawn_bottom
	jg L0FF3
	cmp dx, word ptr _cursor_drawn_top
	jl L0FF3
	call far ptr _mouse_hide_cursor
L0FF3:
	mov cx, word ptr [bp+10h]
	mov dx, word ptr _gfx_screen_row_bytes
	mov ax, word ptr [bp+8]
	cmp ax, cx
	jge L100B
	mov ax, word ptr [bp+0Ch]
	add cx, ax
	sub cx, word ptr [bp+8]
	neg dx
L100B:
	mov si, ax
	add si, si
	mov si, word ptr [si+_gfx_screen_row_offsets]
	mov di, cx
	add di, di
	mov di, word ptr [di+_gfx_screen_row_offsets]
	mov ax, word ptr [bp+6]
	sar ax, 1
	sar ax, 1
	sar ax, 1
	add si, ax
	mov bx, word ptr [bp+0Eh]
	sar bx, 1
	sar bx, 1
	sar bx, 1
	add di, bx
	mov bh, al
	mov ax, word ptr [bp+0Ah]
	sar ax, 1
	sar ax, 1
	sar ax, 1
	sub al, bh
	inc al
	cmp bh, bl
	jge L104F
	std
	add dx, ax
	add di, ax
	dec di
	add si, ax
	dec si
	jmp short L1051
L104F:
	sub dx, ax
L1051:
	mov bx, word ptr _gfx_video_segment
	mov ds, bx
	mov es, bx
	mov bx, word ptr [bp+0Ch]
	sub bx, word ptr [bp+8]
	inc bx
L1060:
	mov cx, ax
	rep movsb
	add di, dx
	add si, dx
	dec bx
	jne L1060
	cld
	pop ds
	test byte ptr _cursor_update_lock, 0FFh
	jne L1095
	test byte ptr _cursor_show_level, 0FFh
	je L1089
	test byte ptr _cursor_drawn_flag, 0FFh
	je L1095
	call far ptr _mouse_refresh_cursor
	jmp short L1095
L1089:
	test byte ptr _kbd_pointer_suppressed, 0FFh
	jne L1095
	call far ptr _mouse_show_cursor
L1095:
	dec byte ptr _gfx_cursor_draw_lock
	pop di
	pop si
	pop bp
	retf
_gfx_mono_move_linear_box	endp

; Copies a screen rectangle from one display position to another using the monochrome one-bit
; driver?s native pixel layout. The recorded static call path contains no S/R draw or SaveRec
; write.
_gfx_mono_move_box	proc	far
	push bp
	mov bp, sp
	push si
	push di
	push ds
	inc byte ptr _gfx_cursor_draw_lock
	test byte ptr _cursor_update_lock, 0FFh
	jne L10DA
	mov ax, word ptr [bp+8]
	mov dx, word ptr [bp+0Ch]
	cmp ax, word ptr _cursor_drawn_bottom
	jg L10DA
	cmp dx, word ptr _cursor_drawn_top
	jl L10DA
	mov ax, word ptr [bp+6]
	mov dx, word ptr [bp+0Ah]
	cmp ax, word ptr _cursor_drawn_right
	jg L10DA
	cmp dx, word ptr _cursor_drawn_left
	jl L10DA
	call far ptr _mouse_hide_cursor
	jmp L110D
L10DA:
	mov ax, word ptr [bp+0Eh]
	mov dx, ax
	add dx, word ptr [bp+0Ah]
	sub dx, word ptr [bp+6]
	cmp ax, word ptr _cursor_drawn_right
	jg L110D
	cmp dx, word ptr _cursor_drawn_left
	jl L110D
	mov ax, word ptr [bp+10h]
	mov dx, ax
	add dx, word ptr [bp+0Ch]
	sub dx, word ptr [bp+8]
	cmp ax, word ptr _cursor_drawn_bottom
	jg L110D
	cmp dx, word ptr _cursor_drawn_top
	jl L110D
	call far ptr _mouse_hide_cursor
L110D:
	mov cx, word ptr [bp+10h]
	mov dx, word ptr _gfx_screen_row_bytes
	mov ax, word ptr [bp+8]
	cmp ax, cx
	jge L1125
	mov ax, word ptr [bp+0Ch]
	add cx, ax
	sub cx, word ptr [bp+8]
	neg dx
L1125:
	mov si, ax
	add si, si
	mov si, word ptr [si+_gfx_screen_row_offsets]
	mov di, cx
	add di, di
	mov di, word ptr [di+_gfx_screen_row_offsets]
	mov ax, word ptr [bp+6]
	sar ax, 1
	sar ax, 1
	sar ax, 1
	add si, ax
	mov bx, word ptr [bp+0Eh]
	sar bx, 1
	sar bx, 1
	sar bx, 1
	add di, bx
	mov bh, al
	mov ax, word ptr [bp+0Ah]
	sar ax, 1
	sar ax, 1
	sar ax, 1
	sub al, bh
	inc al
	cmp bh, bl
	jge L1169
	std
	add dx, ax
	add di, ax
	dec di
	add si, ax
	dec si
	jmp short L116B
L1169:
	sub dx, ax
L116B:
	mov bx, word ptr _gfx_video_segment
	mov ds, bx
	mov es, bx
	mov bx, word ptr [bp+0Ch]
	sub bx, word ptr [bp+8]
	inc bx
	and dx, dx
	js L11CF
L117E:
	mov cx, ax
	push di
	push si
	rep movsb
	pop si
	pop di
	add di, 2000h
	jns L1190
	add di, 805Ah
L1190:
	add si, 2000h
	jns L119A
	add si, 805Ah
L119A:
	dec bx
	jne L117E
L119D:
	cld
	pop ds
	test byte ptr _cursor_update_lock, 0FFh
	jne L11C7
	test byte ptr _cursor_show_level, 0FFh
	je L11BB
	test byte ptr _cursor_drawn_flag, 0FFh
	je L11C7
	call far ptr _mouse_refresh_cursor
	jmp short L11C7
L11BB:
	test byte ptr _kbd_pointer_suppressed, 0FFh
	jne L11C7
	call far ptr _mouse_show_cursor
L11C7:
	dec byte ptr _gfx_cursor_draw_lock
	pop di
	pop si
	pop bp
	retf
L11CF:
	mov cx, ax
	push si
	push di
	rep movsb
	pop di
	pop si
	sub di, 2000h
	jns L11E1
	sub di, 805Ah
L11E1:
	sub si, 2000h
	jns L11EB
	sub si, 805Ah
L11EB:
	dec bx
	jne L11CF
	jmp L119D
_gfx_mono_move_box	endp

; Copies a rectangle in the banked 640?400 monochrome layout. The recorded static call path
; contains no S/R draw or SaveRec write.
_gfx_mono_move_box_640x400	proc	far
	push bp
	mov bp, sp
	push si
	push di
	push ds
	inc byte ptr _gfx_cursor_draw_lock
	test byte ptr _cursor_update_lock, 0FFh
	jne L122D
	mov ax, word ptr [bp+8]
	mov dx, word ptr [bp+0Ch]
	cmp ax, word ptr _cursor_drawn_bottom
	jg L122D
	cmp dx, word ptr _cursor_drawn_top
	jl L122D
	mov ax, word ptr [bp+6]
	mov dx, word ptr [bp+0Ah]
	cmp ax, word ptr _cursor_drawn_right
	jg L122D
	cmp dx, word ptr _cursor_drawn_left
	jl L122D
	call far ptr _mouse_hide_cursor
	jmp L1260
L122D:
	mov ax, word ptr [bp+0Eh]
	mov dx, ax
	add dx, word ptr [bp+0Ah]
	sub dx, word ptr [bp+6]
	cmp ax, word ptr _cursor_drawn_right
	jg L1260
	cmp dx, word ptr _cursor_drawn_left
	jl L1260
	mov ax, word ptr [bp+10h]
	mov dx, ax
	add dx, word ptr [bp+0Ch]
	sub dx, word ptr [bp+8]
	cmp ax, word ptr _cursor_drawn_bottom
	jg L1260
	cmp dx, word ptr _cursor_drawn_top
	jl L1260
	call far ptr _mouse_hide_cursor
L1260:
	mov cx, word ptr [bp+10h]
	mov dx, word ptr _gfx_screen_row_bytes
	mov ax, word ptr [bp+8]
	cmp ax, cx
	jge L1278
	mov ax, word ptr [bp+0Ch]
	add cx, ax
	sub cx, word ptr [bp+8]
	neg dx
L1278:
	mov si, ax
	add si, si
	mov si, word ptr [si+_gfx_screen_row_offsets]
	mov di, cx
	add di, di
	mov di, word ptr [di+_gfx_screen_row_offsets]
	mov ax, word ptr [bp+6]
	sar ax, 1
	sar ax, 1
	sar ax, 1
	add si, ax
	mov bx, word ptr [bp+0Eh]
	sar bx, 1
	sar bx, 1
	sar bx, 1
	add di, bx
	mov bh, al
	mov ax, word ptr [bp+0Ah]
	sar ax, 1
	sar ax, 1
	sar ax, 1
	sub al, bh
	inc al
	cmp bh, bl
	jge L12BC
	std
	add dx, ax
	add di, ax
	dec di
	add si, ax
	dec si
	jmp short L12BE
L12BC:
	sub dx, ax
L12BE:
	mov bx, word ptr _gfx_video_segment
	mov ds, bx
	mov es, bx
	mov bx, word ptr [bp+0Ch]
	sub bx, word ptr [bp+8]
	inc bx
	and dx, dx
	js L1322
L12D1:
	mov cx, ax
	push si
	push di
	rep movsb
	pop di
	pop si
	add di, 2000h
	jns L12E3
	add di, 8050h
L12E3:
	add si, 2000h
	jns L12ED
	add si, 8050h
L12ED:
	dec bx
	jne L12D1
L12F0:
	cld
	pop ds
	test byte ptr _cursor_update_lock, 0FFh
	jne L131A
	test byte ptr _cursor_show_level, 0FFh
	je L130E
	test byte ptr _cursor_drawn_flag, 0FFh
	je L131A
	call far ptr _mouse_refresh_cursor
	jmp short L131A
L130E:
	test byte ptr _kbd_pointer_suppressed, 0FFh
	jne L131A
	call far ptr _mouse_show_cursor
L131A:
	dec byte ptr _gfx_cursor_draw_lock
	pop di
	pop si
	pop bp
	retf
L1322:
	mov cx, ax
	push si
	push di
	rep movsb
	pop di
	pop si
	sub di, 2000h
	jns L1334
	sub di, 8050h
L1334:
	sub si, 2000h
	jns L133E
	sub si, 8050h
L133E:
	dec bx
	jne L1322
	jmp L12F0
_gfx_mono_move_box_640x400	endp

; Draws the selected Life-tile bitmap to the screen through this display driver. The recorded
; static call path contains no S/R draw or SaveRec write.
_gfx_mono_draw_life_tile	proc	far
	push bp
	mov bp, sp
	push si
	push di
	push ds
	les di, dword ptr [bp+0Eh]
	lds si, dword ptr [bp+0Ah]
	mov bx, word ptr [bp+12h]
	push bp
	lea bp, _gfx_row_scratch
	lodsw
	mov dx, word ptr es:[di]
	xor ax, dx
	and ax, word ptr es:[bx+di]
	xor ax, dx
	mov word ptr [bp], ax
	add bp, 2
	add di, 2
	lodsw
	mov dx, word ptr es:[di]
	xor ax, dx
	and ax, word ptr es:[bx+di]
	xor ax, dx
	mov word ptr [bp], ax
	add bp, 2
	add di, 2
	lodsw
	mov dx, word ptr es:[di]
	xor ax, dx
	and ax, word ptr es:[bx+di]
	xor ax, dx
	mov word ptr [bp], ax
	add bp, 2
	add di, 2
	lodsw
	mov dx, word ptr es:[di]
	xor ax, dx
	and ax, word ptr es:[bx+di]
	xor ax, dx
	mov word ptr [bp], ax
	add bp, 2
	add di, 2
	lodsw
	mov dx, word ptr es:[di]
	xor ax, dx
	and ax, word ptr es:[bx+di]
	xor ax, dx
	mov word ptr [bp], ax
	add bp, 2
	add di, 2
	lodsw
	mov dx, word ptr es:[di]
	xor ax, dx
	and ax, word ptr es:[bx+di]
	xor ax, dx
	mov word ptr [bp], ax
	add bp, 2
	add di, 2
	lodsw
	mov dx, word ptr es:[di]
	xor ax, dx
	and ax, word ptr es:[bx+di]
	xor ax, dx
	mov word ptr [bp], ax
	add bp, 2
	add di, 2
	lodsw
	mov dx, word ptr es:[di]
	xor ax, dx
	and ax, word ptr es:[bx+di]
	xor ax, dx
	mov word ptr [bp], ax
	add bp, 2
	add di, 2
	lodsw
	mov dx, word ptr es:[di]
	xor ax, dx
	and ax, word ptr es:[bx+di]
	xor ax, dx
	mov word ptr [bp], ax
	add bp, 2
	add di, 2
	lodsw
	mov dx, word ptr es:[di]
	xor ax, dx
	and ax, word ptr es:[bx+di]
	xor ax, dx
	mov word ptr [bp], ax
	add bp, 2
	add di, 2
	lodsw
	mov dx, word ptr es:[di]
	xor ax, dx
	and ax, word ptr es:[bx+di]
	xor ax, dx
	mov word ptr [bp], ax
	add bp, 2
	add di, 2
	lodsw
	mov dx, word ptr es:[di]
	xor ax, dx
	and ax, word ptr es:[bx+di]
	xor ax, dx
	mov word ptr [bp], ax
	add bp, 2
	add di, 2
	lodsw
	mov dx, word ptr es:[di]
	xor ax, dx
	and ax, word ptr es:[bx+di]
	xor ax, dx
	mov word ptr [bp], ax
	add bp, 2
	add di, 2
	lodsw
	mov dx, word ptr es:[di]
	xor ax, dx
	and ax, word ptr es:[bx+di]
	xor ax, dx
	mov word ptr [bp], ax
	add bp, 2
	add di, 2
	lodsw
	mov dx, word ptr es:[di]
	xor ax, dx
	and ax, word ptr es:[bx+di]
	xor ax, dx
	mov word ptr [bp], ax
	add bp, 2
	add di, 2
	lodsw
	mov dx, word ptr es:[di]
	xor ax, dx
	and ax, word ptr es:[bx+di]
	xor ax, dx
	mov word ptr [bp], ax
	add bp, 2
	add di, 2
	pop bp
	pop ds
	mov ax, 10h
	push ax
	push ax
	push ds
	lea ax, _gfx_row_scratch
	push ax
	push word ptr [bp+8]
	push word ptr [bp+6]
	call far ptr _gfx_mono_gputpics
	add sp, 0Ch
	pop di
	pop si
	pop bp
	retf
_gfx_mono_draw_life_tile	endp

; Composes the selected Life-tile pixels into the monochrome one-bit driver?s intermediate bitmap
; buffer. The recorded static call path contains no S/R draw or SaveRec write.
_gfx_mono_compose_life_tile	proc	far
	push bp
	mov bp, sp
	push si
	push di
	push ds
	les di, dword ptr [bp+0Ah]
	lds si, dword ptr [bp+6]
	mov bx, word ptr [bp+0Eh]
	push bp
	lea bp, _gfx_row_scratch
	lodsw
	mov dx, word ptr es:[di]
	xor ax, dx
	and ax, word ptr es:[bx+di]
	xor ax, dx
	mov word ptr [bp], ax
	add bp, 2
	add di, 2
	lodsw
	mov dx, word ptr es:[di]
	xor ax, dx
	and ax, word ptr es:[bx+di]
	xor ax, dx
	mov word ptr [bp], ax
	add bp, 2
	add di, 2
	lodsw
	mov dx, word ptr es:[di]
	xor ax, dx
	and ax, word ptr es:[bx+di]
	xor ax, dx
	mov word ptr [bp], ax
	add bp, 2
	add di, 2
	lodsw
	mov dx, word ptr es:[di]
	xor ax, dx
	and ax, word ptr es:[bx+di]
	xor ax, dx
	mov word ptr [bp], ax
	add bp, 2
	add di, 2
	lodsw
	mov dx, word ptr es:[di]
	xor ax, dx
	and ax, word ptr es:[bx+di]
	xor ax, dx
	mov word ptr [bp], ax
	add bp, 2
	add di, 2
	lodsw
	mov dx, word ptr es:[di]
	xor ax, dx
	and ax, word ptr es:[bx+di]
	xor ax, dx
	mov word ptr [bp], ax
	add bp, 2
	add di, 2
	lodsw
	mov dx, word ptr es:[di]
	xor ax, dx
	and ax, word ptr es:[bx+di]
	xor ax, dx
	mov word ptr [bp], ax
	add bp, 2
	add di, 2
	lodsw
	mov dx, word ptr es:[di]
	xor ax, dx
	and ax, word ptr es:[bx+di]
	xor ax, dx
	mov word ptr [bp], ax
	add bp, 2
	add di, 2
	lodsw
	mov dx, word ptr es:[di]
	xor ax, dx
	and ax, word ptr es:[bx+di]
	xor ax, dx
	mov word ptr [bp], ax
	add bp, 2
	add di, 2
	lodsw
	mov dx, word ptr es:[di]
	xor ax, dx
	and ax, word ptr es:[bx+di]
	xor ax, dx
	mov word ptr [bp], ax
	add bp, 2
	add di, 2
	lodsw
	mov dx, word ptr es:[di]
	xor ax, dx
	and ax, word ptr es:[bx+di]
	xor ax, dx
	mov word ptr [bp], ax
	add bp, 2
	add di, 2
	lodsw
	mov dx, word ptr es:[di]
	xor ax, dx
	and ax, word ptr es:[bx+di]
	xor ax, dx
	mov word ptr [bp], ax
	add bp, 2
	add di, 2
	lodsw
	mov dx, word ptr es:[di]
	xor ax, dx
	and ax, word ptr es:[bx+di]
	xor ax, dx
	mov word ptr [bp], ax
	add bp, 2
	add di, 2
	lodsw
	mov dx, word ptr es:[di]
	xor ax, dx
	and ax, word ptr es:[bx+di]
	xor ax, dx
	mov word ptr [bp], ax
	add bp, 2
	add di, 2
	lodsw
	mov dx, word ptr es:[di]
	xor ax, dx
	and ax, word ptr es:[bx+di]
	xor ax, dx
	mov word ptr [bp], ax
	add bp, 2
	add di, 2
	lodsw
	mov dx, word ptr es:[di]
	xor ax, dx
	and ax, word ptr es:[bx+di]
	xor ax, dx
	mov word ptr [bp], ax
	add bp, 2
	add di, 2
	pop bp
	pop ds
	pop di
	pop si
	pop bp
	retf
_gfx_mono_compose_life_tile	endp

; Selects Hercules graphics mode through the adapter?s control registers. The recorded static call
; path contains no S/R draw or SaveRec write.
_gfx_mono_set_hercules_graphics	proc	far
	mov dx, 3BFh
	mov al, 1
	out dx, al
	mov al, 2
	lea si, _gfx_hercules_crtc_values
	mov bx, 0
	mov cx, 4000h
	call near ptr _gfx_mono_program_mono_crtc
	xor ax, ax
	mov es, ax
	mov byte ptr es:[449h], 6
	mov word ptr es:[44Ah], 5Ah
	retf
_gfx_mono_set_hercules_graphics	endp

; Restores the MDA text-mode adapter settings. The recorded static call path contains no S/R draw
; or SaveRec write.
_gfx_mono_set_mda_text	proc	far
	mov al, 20h
	lea si, _gfx_mda_text_crtc_values
	mov bx, 720h
	mov cx, 7D0h
	call near ptr _gfx_mono_program_mono_crtc
	xor ax, ax
	mov es, ax
	mov byte ptr es:[449h], 7
	mov word ptr es:[44Ah], 50h
	retf
_gfx_mono_set_mda_text	endp

; Programs the monochrome adapter CRTC registers with the selected display timing values. The
; recorded static call path contains no S/R draw or SaveRec write.
_gfx_mono_program_mono_crtc	proc	far
	push ds
	push es
	push ax
	push bx
	push cx
	mov dx, 3B8h
	out dx, al
	mov dx, 3B4h
	mov cx, 0Ch
	xor ah, ah
L1669:
	mov al, ah
	out dx, al
	cld
	inc dx
	lodsb
	out dx, al
	inc ah
	dec dx
	loop L1669
	pop cx
	mov ax, 0B000h
	mov es, ax
	xor di, di
	pop ax
	rep stosw
	mov dx, 3B8h
	pop ax
	add al, 8
	out dx, al
	pop es
	pop ds
	retn
_gfx_mono_program_mono_crtc	endp

S01A_TEXT	ends
	end
