; Draws clipped lines using Bresenham stepping. It dispatches to bitmap plot routines for each
; display format.
; File name and folder are ours, inferred from the DOS routines or storage defined here.
; DOS: resident code; segment 16B5; complete original translation unit.
; Windows: unknown; no confirmed function pair identifies a symbol group.
; Build profile: masm510; /Mx.
;
; Root code frame 16B5, linear 16B58-171C2.
; Genuine assembly: 'add bp,6' argument frames, near plot/init procedures dispatched through DGROUP
; tables of near code offsets (call word ptr [bx+table]), a shared clip subroutine returning in the
; carry flag, pushf/cld/popf around the indirect call, push es; push ds; push si; push di saves
; (MSC saves DI first, rule ASM-2) and pop bp without mov sp,bp (rule ASM-1).  The dispatch
; tables at DGROUP 1E00/1F98 hold near offsets of this segment (defined below with the module's _DATA).
;
; Descriptive symbol notes from DOS (names are ours):
; line_bitmap_width_pixels: graphics/lines.asm: target setup copies bitmap header word 0; init
;   routines derive storage stride from it.
; line_bitmap_height_pixels: graphics/lines.asm: target setup copies bitmap header word 1; init
;   fills one row-offset entry per row.
; line_clip_max_x: graphics/lines.asm: target setup stores width-1; clipper rejects/clips x
;   beyond this inclusive pixel bound.
; line_clip_max_y: graphics/lines.asm: target setup stores height-1; clipper rejects/clips y
;   beyond this inclusive pixel bound.
; line_bitmap_bits_segment: graphics/lines.asm: target setup saves ES of the bitmap; line
;   rasterizers load ES from it before pixel writes.
; line_bitmap_bits_offset: graphics/lines.asm: target setup stores bitmap offset+4, after
;   width/height header; row-offset initialization starts here.
; line_abs_dx_work: graphics/lines.asm: rasterizers store absolute endpoint x difference and
;   sometimes increment it for equal slopes; mutable span scratch, not always the raw distance.
; line_abs_dy_work: graphics/lines.asm: rasterizers store absolute endpoint y difference; used
;   in slope/iteration calculations.
; line_negative_dx: graphics/lines.asm: rasterizers store 1 iff original x2-x1 is negative, else
;   0; controls endpoint swaps and iteration direction.
; line_negative_dy: graphics/lines.asm: rasterizers store 1 iff original y2-y1 is negative, else
;   0; controls iteration direction.
; line_endpoints_swapped: graphics/lines.asm: clipper clears this word then XORs 1 for each
;   endpoint exchange and restores the original endpoint order on success. It is not an outcode
;   despite the older registry grounding.
; line_colour_work: graphics/lines.asm: line rasterizers save input AX after clipping, then
;   mask/replicate it for pixel writes; per-call colour scratch.
; line_bitmap_row_offsets: graphics/lines.asm: init fills word entries with the bits offset plus
;   cumulative row stride, one entry per header height; line paths index by doubled y.
; line_rowbytes_div_four: line initialization takes its derived row-byte count, shifts right
;   twice, stores it here; rasterizers add it while advancing bitmap data.

_DATA	segment word public 'DATA'
; 16B5 private data (DGROUP:1DE8-1F9D): line state (end points, deltas, error terms, the far
; destination at 1DF0/1DF2, step bytes), the per-mode init dispatch table (1E00: near offsets of
; this segment), a 200-word row-offset table filled at run time (1E06), the current plot
; procedure (1F96) and the per-mode plot dispatch table (1F98).
; graphics/lines.asm: target setup copies bitmap header word 0; init routines
; derive storage stride from it.
_line_bitmap_width_pixels	dw	0
; graphics/lines.asm: target setup copies bitmap header word 1; init fills one
; row-offset entry per row.
_line_bitmap_height_pixels	dw	0
; graphics/lines.asm: target setup stores width-1; clipper rejects/clips x
; beyond this inclusive pixel bound.
_line_clip_max_x	dw	0
; graphics/lines.asm: target setup stores height-1; clipper rejects/clips y
; beyond this inclusive pixel bound.
_line_clip_max_y	dw	0
; graphics/lines.asm: target setup saves ES of the bitmap; line rasterizers
; load ES from it before pixel writes.
_line_bitmap_bits_segment	dw	0
; graphics/lines.asm: target setup stores bitmap offset+4, after width/height
; header; row-offset initialization starts here.
_line_bitmap_bits_offset	dw	0
; graphics/lines.asm: rasterizers store absolute endpoint x difference and
; sometimes increment it for equal slopes; mutable span scratch, not always
; the raw distance.
_line_abs_dx_work	dw	0
; graphics/lines.asm: rasterizers store absolute endpoint y difference; used
; in slope/iteration calculations.
_line_abs_dy_work	dw	0
; graphics/lines.asm: rasterizers store 1 iff original x2-x1 is negative, else
; 0; controls endpoint swaps and iteration direction.
_line_negative_dx	db	0
; graphics/lines.asm: rasterizers store 1 iff original y2-y1 is negative, else
; 0; controls iteration direction.
_line_negative_dy	db	0
; graphics/lines.asm: clipper clears this word then XORs 1 for each endpoint
; exchange and restores the original endpoint order on success. It is not an
; outcode despite the older registry grounding.
_line_endpoints_swapped	dw	0
; graphics/lines.asm: line rasterizers save input AX after clipping, then
; mask/replicate it for pixel writes; per-call colour scratch.
_line_colour_work	dw	0
; line initialization takes its derived row-byte count, shifts right twice,
; stores it here; rasterizers add it while advancing bitmap data. Exact
; formula is proven, broader layout interpretation remains open.
_line_rowbytes_div_four	dw	0
; gfx_buffer_line_target selects one of the three named setup routines from
; this word table using the supplied buffer format. DOS: root:16B5:0033
; gfx_buffer_line_target.
_gfx_buffer_line_init_table	dw	_gfx_buffer_line_init_mono, _gfx_buffer_line_init_packed4, _gfx_buffer_line_init_planar
; graphics/lines.asm: init fills word entries with the bits offset plus
; cumulative row stride, one entry per header height; line paths index by
; doubled y. Declared 200 words; bounds are not newly proven.
_line_bitmap_row_offsets	dw	200 dup (0)
; buffer-line setup copies a callback from g_1F98 here; the public line entry
; invokes this near pointer. DOS: root:16B5:0008 gfx_buffer_line,
; root:16B5:0033 gfx_buffer_line_target.
_gfx_buffer_line_draw_pointer	dw	0
; the three entries point to gfx_buffer_line_mono, gfx_buffer_line_packed4 and
; gfx_buffer_line_planar4; setup selects the matching entry. DOS:
; root:16B5:0033 gfx_buffer_line_target.
_gfx_buffer_line_draw_table	dw	_gfx_buffer_line_mono, _gfx_buffer_line_packed4, _gfx_buffer_line_planar4
_DATA	ends
DGROUP	group	_DATA

LINE_TEXT	segment word public 'CODE'
	assume	cs:LINE_TEXT, ds:DGROUP

	public	_gfx_buffer_line
	public	_gfx_buffer_line_target
	public	_gfx_buffer_line_init_mono
	public	_gfx_buffer_line_init_planar
	public	_gfx_buffer_line_init_packed4
	public	_gfx_buffer_line_mono
	public	_gfx_buffer_line_planar4
	public	_gfx_buffer_line_packed4
	public	_gfx_buffer_clip_line

; Draws one clipped line into the currently selected off-screen bitmap by dispatching to its
; format-specific rasterizer. The recorded static call path contains no S/R draw or SaveRec write.
_gfx_buffer_line	proc	far
	push bp
	mov bp, sp
	add bp, 6
	push es
	push ds
	push si
	push di
	mov ax, DGROUP
	mov ds, ax
	mov di, word ptr [bp]
	mov si, word ptr [bp+2]
	mov bx, word ptr [bp+4]
	mov dx, word ptr [bp+6]
	mov ax, word ptr [bp+8]
	pushf
	cld
	call word ptr _gfx_buffer_line_draw_pointer
	popf
	pop di
	pop si
	pop ds
	pop es
	pop bp
	retf
_gfx_buffer_line	endp

; Reads the target bitmap dimensions and pixel-data pointer, builds row offsets, and selects the
; matching line initializer and drawing routine. The recorded static call path contains no S/R
; draw or SaveRec write.
_gfx_buffer_line_target	proc	far
	push bp
	mov bp, sp
	add bp, 6
	push es
	push ds
	push si
	push di
	mov ax, DGROUP
	mov ds, ax
	les bx, dword ptr [bp]
	mov ax, word ptr es:[bx]
	mov word ptr _line_bitmap_width_pixels, ax
	dec ax
	mov word ptr _line_clip_max_x, ax
	add bx, 2
	mov ax, word ptr es:[bx]
	mov word ptr _line_bitmap_height_pixels, ax
	dec ax
	mov word ptr _line_clip_max_y, ax
	add bx, 2
	mov word ptr _line_bitmap_bits_offset, bx
	mov word ptr _line_bitmap_bits_segment, es
	mov bx, word ptr [bp+4]
	shl bx, 1
	push bx
	call word ptr [bx+_gfx_buffer_line_init_table]
	pop bx
	mov ax, word ptr [bx+_gfx_buffer_line_draw_table]
	mov word ptr _gfx_buffer_line_draw_pointer, ax
	pop di
	pop si
	pop ds
	pop es
	pop bp
	retf
_gfx_buffer_line_target	endp

; Builds row offsets and bytes-per-four-pixels for a packed monochrome bitmap target. The recorded
; static call path contains no S/R draw or SaveRec write.
_gfx_buffer_line_init_mono	proc	near
	mov bx, word ptr _line_bitmap_width_pixels
	shr bx, 1
	shr bx, 1
L0087:
	shr bx, 1
	mov di, offset DGROUP:_line_bitmap_row_offsets
	mov ax, ds
	mov es, ax
	mov ax, word ptr _line_bitmap_bits_offset
	mov cx, word ptr _line_bitmap_height_pixels
L0097:
	stosw
	add ax, bx
	loop L0097
	shr bx, 1
	shr bx, 1
	mov word ptr _line_rowbytes_div_four, bx
	retn
_gfx_buffer_line_init_mono	endp

; Builds row offsets and plane stride for a four-plane bitmap target. The recorded static call
; path contains no S/R draw or SaveRec write.
_gfx_buffer_line_init_planar	proc	near
	mov bx, word ptr _line_bitmap_width_pixels
	jmp L0087
_gfx_buffer_line_init_planar	endp

; Builds row offsets and byte stride for a packed four-bit bitmap target. The recorded static call
; path contains no S/R draw or SaveRec write.
_gfx_buffer_line_init_packed4	proc	near
	mov bx, word ptr _line_bitmap_width_pixels
	jmp L0087
_gfx_buffer_line_init_packed4	endp

; Rasterizes a clipped line into one-bit monochrome bitmap pixels using the supplied colour bit.
; The recorded static call path contains no S/R draw or SaveRec write.
_gfx_buffer_line_mono	proc	near
	call near ptr _gfx_buffer_clip_line
	jae L00B7
	retn
L00B7:
	mov es, word ptr _line_bitmap_bits_segment
	mov word ptr _line_colour_work, ax
	xor ax, ax
	mov cx, dx
	sub cx, si
	jns L00C9
	inc ax
	neg cx
L00C9:
	mov word ptr _line_abs_dy_work, cx
	mov byte ptr _line_negative_dy, al
	xor ax, ax
	mov cx, bx
	sub cx, di
	jns L00DB
	inc ax
	neg cx
L00DB:
	mov word ptr _line_abs_dx_work, cx
	mov byte ptr _line_negative_dx, al
	xor ax, ax
	cmp cx, word ptr _line_abs_dy_work
	je L00EE
	jbe L0165
	jmp short L00F3
L00EE:
	inc word ptr _line_abs_dx_work
	dec ax
L00F3:
	mov bp, 1
	cmp byte ptr _line_negative_dy, 0
	je L00FF
	neg bp
L00FF:
	cmp byte ptr _line_negative_dx, 0
	je L010C
	xchg di, bx
	xchg si, dx
	neg bp
L010C:
	xor ax, ax
	mov dx, word ptr _line_abs_dy_work
	mov cx, word ptr _line_abs_dx_work
	div cx
	mov dx, ax
	mov cx, word ptr _line_abs_dx_work
	or cx, cx
	je L0164
	mov ax, word ptr _line_colour_work
	and ax, 1
	mov bx, 0FFFFh
L012B:
	push di
	push bx
	push cx
	mov bx, si
	shl bx, 1
	mov bx, word ptr [bx+_line_bitmap_row_offsets]
	mov cx, di
	shr di, 1
	shr di, 1
	shr di, 1
	and cx, 7
	xor cx, 7
	add bx, di
	mov ch, byte ptr es:[bx]
	ror ch, cl
	and ch, 0FEh
	or ch, al
	rol ch, cl
	mov byte ptr es:[bx], ch
	pop cx
	pop bx
	pop di
	inc di
	add bx, dx
	jb L0160
	loop L012B
	retn
L0160:
	add si, bp
	loop L012B
L0164:
	retn
L0165:
	mov bp, 1
	cmp byte ptr _line_negative_dx, 0
	je L0171
	neg bp
L0171:
	cmp byte ptr _line_negative_dy, 0
	je L017E
	xchg di, bx
	xchg si, dx
	neg bp
L017E:
	xor ax, ax
	mov dx, word ptr _line_abs_dx_work
	mov cx, word ptr _line_abs_dy_work
	div cx
	mov dx, ax
	mov cx, word ptr _line_abs_dy_work
	inc cx
	mov ax, word ptr _line_colour_work
	and ax, 1
	mov bx, 0FFFFh
L019A:
	push di
	push bx
	push cx
	mov bx, si
	shl bx, 1
	mov bx, word ptr [bx+_line_bitmap_row_offsets]
	mov cx, di
	shr di, 1
	shr di, 1
	shr di, 1
	and cx, 7
	xor cx, 7
	add bx, di
	mov ch, byte ptr es:[bx]
	ror ch, cl
	and ch, 0FEh
	or ch, al
	rol ch, cl
	mov byte ptr es:[bx], ch
	pop cx
	pop bx
	pop di
	inc si
	add bx, dx
	jb L01CF
	loop L019A
	retn
L01CF:
	add di, bp
	loop L019A
	retn
_gfx_buffer_line_mono	endp

; Rasterizes a clipped line into four planar bitmaps, distributing the four-bit colour across
; planes. The recorded static call path contains no S/R draw or SaveRec write.
_gfx_buffer_line_planar4	proc	near
	call near ptr _gfx_buffer_clip_line
	jae L01DA
	retn
L01DA:
	mov es, word ptr _line_bitmap_bits_segment
	mov word ptr _line_colour_work, ax
	xor ax, ax
	mov cx, dx
	sub cx, si
	jns L01EC
	inc ax
	neg cx
L01EC:
	mov word ptr _line_abs_dy_work, cx
	mov byte ptr _line_negative_dy, al
	xor ax, ax
	mov cx, bx
	sub cx, di
	jns L01FE
	inc ax
	neg cx
L01FE:
	mov word ptr _line_abs_dx_work, cx
	mov byte ptr _line_negative_dx, al
	xor ax, ax
	cmp cx, word ptr _line_abs_dy_work
	je L0212
	ja L0217
	jmp near ptr L02E8
L0212:
	inc word ptr _line_abs_dx_work
	dec ax
L0217:
	mov bp, 1
	cmp byte ptr _line_negative_dy, 0
	je L0223
	neg bp
L0223:
	cmp byte ptr _line_negative_dx, 0
	je L0230
	xchg di, bx
	xchg si, dx
	neg bp
L0230:
	xor ax, ax
	mov dx, word ptr _line_abs_dy_work
	mov cx, word ptr _line_abs_dx_work
	div cx
	mov dx, ax
	mov cx, word ptr _line_abs_dx_work
	mov ax, word ptr _line_colour_work
	mov bx, 0FFFFh
	or cx, cx
	jne L024D
	retn
L024D:
	push di
	push bx
	push cx
	mov cx, di
	and ax, 0Fh
	shr di, 1
	shr di, 1
	shr di, 1
	and cx, 7
	xor cx, 7
	mov bx, si
	shl bx, 1
	mov bx, word ptr [bx+_line_bitmap_row_offsets]
	add bx, di
	mov ah, al
	mov ch, byte ptr es:[bx]
	ror ch, cl
	and ch, 0FEh
	and al, 1
	or ch, al
	rol ch, cl
	mov byte ptr es:[bx], ch
	add bx, word ptr _line_rowbytes_div_four
	mov al, ah
	shr al, 1
	mov ch, byte ptr es:[bx]
	ror ch, cl
	and ch, 0FEh
	and al, 1
	or ch, al
	rol ch, cl
	mov byte ptr es:[bx], ch
	add bx, word ptr _line_rowbytes_div_four
	mov al, ah
	shr al, 1
	shr al, 1
	mov ch, byte ptr es:[bx]
	ror ch, cl
	and ch, 0FEh
	and al, 1
	or ch, al
	rol ch, cl
	mov byte ptr es:[bx], ch
	add bx, word ptr _line_rowbytes_div_four
	mov al, ah
	shr al, 1
	shr al, 1
	shr al, 1
	and al, 1
	mov ch, byte ptr es:[bx]
	ror ch, cl
	and ch, 0FEh
	or ch, al
	rol ch, cl
	mov byte ptr es:[bx], ch
	mov al, ah
	pop cx
	pop bx
	pop di
	inc di
	add bx, dx
	jb L02DF
	dec cx
	je L02E7
	jmp L024D
L02DF:
	add si, bp
	dec cx
	je L02E7
	jmp L024D
L02E7:
	retn
L02E8:
	mov bp, 1
	cmp byte ptr _line_negative_dx, 0
	je L02F4
	neg bp
L02F4:
	cmp byte ptr _line_negative_dy, 0
	je L0301
	xchg di, bx
	xchg si, dx
	neg bp
L0301:
	xor ax, ax
	mov dx, word ptr _line_abs_dx_work
	mov cx, word ptr _line_abs_dy_work
	div cx
	mov dx, ax
	mov cx, word ptr _line_abs_dy_work
	inc cx
	mov ax, word ptr _line_colour_work
	mov bx, 0FFFFh
L031A:
	push di
	push bx
	push cx
	mov cx, di
	and ax, 0Fh
	shr di, 1
	shr di, 1
	shr di, 1
	and cx, 7
	xor cx, 7
	mov bx, si
	shl bx, 1
	mov bx, word ptr [bx+_line_bitmap_row_offsets]
	add bx, di
	mov ah, al
	mov ch, byte ptr es:[bx]
	ror ch, cl
	and ch, 0FEh
	and al, 1
	or ch, al
	rol ch, cl
	mov byte ptr es:[bx], ch
	add bx, word ptr _line_rowbytes_div_four
	mov al, ah
	shr al, 1
	mov ch, byte ptr es:[bx]
	ror ch, cl
	and ch, 0FEh
	and al, 1
	or ch, al
	rol ch, cl
	mov byte ptr es:[bx], ch
	add bx, word ptr _line_rowbytes_div_four
	mov al, ah
	shr al, 1
	shr al, 1
	mov ch, byte ptr es:[bx]
	ror ch, cl
	and ch, 0FEh
	and al, 1
	or ch, al
	rol ch, cl
	mov byte ptr es:[bx], ch
	add bx, word ptr _line_rowbytes_div_four
	mov al, ah
	shr al, 1
	shr al, 1
	shr al, 1
	and al, 1
	mov ch, byte ptr es:[bx]
	ror ch, cl
	and ch, 0FEh
	or ch, al
	rol ch, cl
	mov byte ptr es:[bx], ch
	mov al, ah
	pop cx
	pop bx
	pop di
	inc si
	add bx, dx
	jb L03AD
	dec cx
	je L03AC
	jmp L031A
L03AC:
	retn
L03AD:
	add di, bp
	dec cx
	je L03AC
	jmp L031A
_gfx_buffer_line_planar4	endp

; Rasterizes a clipped line into packed four-bit bitmap pixels. The recorded static call path
; contains no S/R draw or SaveRec write.
_gfx_buffer_line_packed4	proc	near
	call near ptr _gfx_buffer_clip_line
	jae L03BB
	retn
L03BB:
	mov es, word ptr _line_bitmap_bits_segment
	mov word ptr _line_colour_work, ax
	xor ax, ax
	mov cx, dx
	sub cx, si
	jns L03CD
	inc ax
	neg cx
L03CD:
	mov word ptr _line_abs_dy_work, cx
	mov byte ptr _line_negative_dy, al
	xor ax, ax
	mov cx, bx
	sub cx, di
	jns L03DF
	inc ax
	neg cx
L03DF:
	mov word ptr _line_abs_dx_work, cx
	mov byte ptr _line_negative_dx, al
	xor ax, ax
	cmp cx, word ptr _line_abs_dy_work
	je L03F2
	jbe L0469
	jmp short L03F7
L03F2:
	inc word ptr _line_abs_dx_work
	dec ax
L03F7:
	mov bp, 1
	cmp byte ptr _line_negative_dy, 0
	je L0403
	neg bp
L0403:
	cmp byte ptr _line_negative_dx, 0
	je L0410
	xchg di, bx
	xchg si, dx
	neg bp
L0410:
	xor ax, ax
	mov dx, word ptr _line_abs_dy_work
	mov cx, word ptr _line_abs_dx_work
	div cx
	mov dx, ax
	mov cx, word ptr _line_abs_dx_work
	or cx, cx
	je L0468
	mov ax, word ptr _line_colour_work
	mov bx, 0FFFFh
	and ax, 0Fh
L042F:
	push di
	push bx
	push cx
	mov bx, si
	shl bx, 1
	mov bx, word ptr [bx+_line_bitmap_row_offsets]
	mov cx, di
	shr di, 1
	and cx, 1
	xor cx, 1
	add bx, di
	mov ch, byte ptr es:[bx]
	shl cl, 1
	shl cl, 1
	ror ch, cl
	and ch, 0F0h
	or ch, al
	rol ch, cl
	mov byte ptr es:[bx], ch
	pop cx
	pop bx
	pop di
	inc di
	add bx, dx
	jb L0464
	loop L042F
	retn
L0464:
	add si, bp
	loop L042F
L0468:
	retn
L0469:
	mov bp, 1
	cmp byte ptr _line_negative_dx, 0
	je L0475
	neg bp
L0475:
	cmp byte ptr _line_negative_dy, 0
	je L0482
	xchg di, bx
	xchg si, dx
	neg bp
L0482:
	xor ax, ax
	mov dx, word ptr _line_abs_dx_work
	mov cx, word ptr _line_abs_dy_work
	div cx
	mov dx, ax
	mov cx, word ptr _line_abs_dy_work
	inc cx
	mov ax, word ptr _line_colour_work
	and ax, 0Fh
	mov bx, 0FFFFh
L049E:
	push di
	push bx
	push cx
	mov bx, si
	shl bx, 1
	mov bx, word ptr [bx+_line_bitmap_row_offsets]
	mov cx, di
	shr di, 1
	and cx, 1
	xor cx, 1
	add bx, di
	mov ch, byte ptr es:[bx]
	shl cl, 1
	shl cl, 1
	ror ch, cl
	and ch, 0F0h
	or ch, al
	rol ch, cl
	mov byte ptr es:[bx], ch
	pop cx
	pop bx
	pop di
	inc si
	add bx, dx
	jb L04D3
	loop L049E
	retn
L04D3:
	add di, bp
	loop L049E
	retn
_gfx_buffer_line_packed4	endp

; clip the segment (SI,DI)-(x2,y2) against the bitmap (Cohen-Sutherland outcodes); CF = rejected
_gfx_buffer_clip_line	proc	near
	push ax
	mov word ptr _line_endpoints_swapped, 0
L04DF:
	xor al, al
	cmp si, 0
	jl L04F9
	cmp si, word ptr _line_clip_max_y
	jg L0508
	cmp di, 0
	jl L0517
	cmp di, word ptr _line_clip_max_x
	jg L051B
	jmp short L051D
L04F9:
	or al, 8
	cmp di, 0
	jl L0517
	cmp di, word ptr _line_clip_max_x
	jg L051B
	jmp short L051D
L0508:
	or al, 4
	cmp di, 0
	jl L0517
	cmp di, word ptr _line_clip_max_x
	jg L051B
	jmp short L051D
L0517:
	or al, 1
	jmp short L051D
L051B:
	or al, 2
L051D:
	mov ah, al
	xchg si, dx
	xchg di, bx
	xor al, al
	cmp si, 0
	jl L053D
	cmp si, word ptr _line_clip_max_y
	jg L054C
	cmp di, 0
	jl L055B
	cmp di, word ptr _line_clip_max_x
	jg L055F
	jmp short L0561
L053D:
	or al, 8
	cmp di, 0
	jl L055B
	cmp di, word ptr _line_clip_max_x
	jg L055F
	jmp short L0561
L054C:
	or al, 4
	cmp di, 0
	jl L055B
	cmp di, word ptr _line_clip_max_x
	jg L055F
	jmp short L0561
L055B:
	or al, 1
	jmp short L0561
L055F:
	or al, 2
L0561:
	xchg si, dx
	xchg di, bx
	test ah, al
	jne L05B1
	or ax, ax
	je L05A3
	cmp di, bx
	jl L057C
	xchg si, dx
	xchg di, bx
	xchg ah, al
	xor word ptr _line_endpoints_swapped, 1
L057C:
	test ah, 1
	jne L05B4
	test al, 2
	jne L05E3
	cmp si, dx
	jl L0594
	xchg si, dx
	xchg di, bx
	xchg ah, al
	xor word ptr _line_endpoints_swapped, 1
L0594:
	test ah, 8
	jne L0613
	test al, 4
	je L05A0
	jmp near ptr L0642
L05A0:
	jmp L04DF
L05A3:
	cmp word ptr _line_endpoints_swapped, 0
	je L05AE
	xchg si, dx
	xchg di, bx
L05AE:
	clc
	pop ax
	retn
L05B1:
	stc
	pop ax
	retn
L05B4:
	push dx
	push bx
	push di
	push si
L05B8:
	mov ax, si
	mov cx, di
	add ax, dx
	add cx, bx
	sar ax, 1
	sar cx, 1
	cmp cx, 0
	je L05D8
	jg L05D2
	mov si, ax
	mov di, cx
	inc di
	jmp L05B8
L05D2:
	mov bx, cx
	mov dx, ax
	jmp L05B8
L05D8:
	pop si
	pop di
	pop bx
	pop dx
	mov si, ax
	mov di, cx
	jmp L04DF
L05E3:
	push dx
	push bx
	push di
	push si
L05E7:
	mov ax, si
	mov cx, di
	add ax, dx
	add cx, bx
	sar ax, 1
	sar cx, 1
	cmp cx, word ptr _line_clip_max_x
	je L0608
	jg L0602
	mov si, ax
	mov di, cx
	inc di
	jmp L05E7
L0602:
	mov bx, cx
	mov dx, ax
	jmp L05E7
L0608:
	pop si
	pop di
	pop bx
	pop dx
	mov dx, ax
	mov bx, cx
	jmp L04DF
L0613:
	push dx
	push bx
	push di
	push si
L0617:
	mov ax, si
	mov cx, di
	add ax, dx
	add cx, bx
	sar ax, 1
	sar cx, 1
	cmp ax, 0
	je L0637
	jg L0631
	mov si, ax
	inc si
	mov di, cx
	jmp L0617
L0631:
	mov bx, cx
	mov dx, ax
	jmp L0617
L0637:
	pop si
	pop di
	pop bx
	pop dx
	mov si, ax
	mov di, cx
	jmp L04DF
L0642:
	push dx
	push bx
	push di
	push si
L0646:
	mov ax, si
	mov cx, di
	add ax, dx
	add cx, bx
	sar ax, 1
	sar cx, 1
	cmp ax, word ptr _line_clip_max_y
	je L0667
	jg L0661
	mov si, ax
	inc si
	mov di, cx
	jmp L0646
L0661:
	mov bx, cx
	mov dx, ax
	jmp L0646
L0667:
	pop si
	pop di
	pop bx
	pop dx
	mov dx, ax
	mov bx, cx
	jmp L04DF
_gfx_buffer_clip_line	endp

LINE_TEXT	ends
	end
