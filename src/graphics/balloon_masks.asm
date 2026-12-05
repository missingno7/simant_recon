; Fills balloon bitmap rows and moves text into their masks. It also converts masks for the
; Tandy representation.
; File name and folder are ours, inferred from the DOS routines or storage defined here.
; DOS: resident code; segment 1699; complete original translation unit.
; Windows: _TEXT, from recorded function pairs in the Windows symbol inventory. This is outside
; the six named application groups.
; Build profile: masm510; /Mx.
;
; Root code frame 1699, linear 16990-16B58.
; Genuine assembly: 'add bp,6' argument frames, DS loaded with DGROUP inside the procs,
; push es; push ds; push si; push di saves (MSC saves DI first, rule ASM-2) and pop bp without
; mov sp,bp (ASM-1).
;
; Descriptive symbol notes from DOS (names are ours):
; balloon_bitmap_row_bytes: balloon_masks.asm: balloon mask copy helpers load bitmap header
;   width, divide by eight and multiply row coordinates by its low byte; scratch word reused per
;   call.
; balloon_mask_width_bytes: balloon_masks.asm: gfx balloon-mask construction derives width in
;   bytes, stores AL here and uses it for row copying and mask generation; per-call byte
;   scratch.
; balloon_mask_height_rows: balloon_masks.asm: gfx balloon-mask construction stores derived row
;   count in AL here and uses it as DH for the row loop; per-call byte scratch.

_DATA	segment word public 'DATA'
; balloon_masks.asm: balloon mask copy helpers load bitmap header width,
; divide by eight and multiply row coordinates by its low byte; scratch word
; reused per call.
_balloon_bitmap_row_bytes		dw	0
		dw	0		; not referenced
; balloon_masks.asm: gfx balloon-mask construction derives width in bytes,
; stores AL here and uses it for row copying and mask generation; per-call
; byte scratch.
_balloon_mask_width_bytes		db	0
; balloon_masks.asm: gfx balloon-mask construction stores derived row count in
; AL here and uses it as DH for the row loop; per-call byte scratch.
_balloon_mask_height_rows		db	0
_DATA	ends
DGROUP	group	_DATA

BALLOON_TEXT	segment word public 'CODE'
	assume	cs:BALLOON_TEXT, ds:DGROUP

	public	_CopyChar
	public	_CopyCharRep
	public	_MoveTextToBalloon
	public	_MaskMono2Tandy
	public	_exchange

; Copies a 16-row, eight-pixel-wide pattern into the destination picture at the supplied cell
; coordinates; its scratch row-byte word is transient. The recorded static call path contains no
; S/R draw or SaveRec write.
_CopyChar	proc	far
	push bp
	mov bp, sp
	add bp, 6
	push es
	push ds
	push si
	push di
	mov ax, DGROUP
	mov ds, ax
	les di, dword ptr [bp+8]
	mov ax, word ptr es:[di]
	add di, 2
	shr ax, 1
	shr ax, 1
	shr ax, 1
	mov word ptr _balloon_bitmap_row_bytes, ax
	add di, 2
	mov ax, word ptr [bp+4]
	add di, ax
	mov ax, word ptr [bp+6]
	mov dx, word ptr _balloon_bitmap_row_bytes
	shl ax, 1
	mul dl
	add di, ax
	mov dx, word ptr _balloon_bitmap_row_bytes
	sub dx, 1
	lds si, dword ptr [bp]
	mov bx, 10h
	cld
L0044:
	movsb
	add di, dx
	dec bx
	jne L0044
	pop di
	pop si
	pop ds
	pop es
	pop bp
	retf
_CopyChar	endp

; Copies the supplied 16-row pattern repeatedly across a destination picture row beginning at the
; requested cell; it writes balloon bitmap pixels only. The recorded static call path contains no
; S/R draw or SaveRec write.
_CopyCharRep	proc	far
	push bp
	mov bp, sp
	add bp, 6
	push es
	push ds
	push si
	push di
	mov ax, DGROUP
	mov ds, ax
	les di, dword ptr [bp+8]
	mov ax, word ptr es:[di]
	add di, 2
	shr ax, 1
	shr ax, 1
	shr ax, 1
	mov word ptr _balloon_bitmap_row_bytes, ax
	add di, 2
	mov ax, word ptr [bp+4]
	add di, ax
	mov ax, word ptr [bp+6]
	mov dx, word ptr _balloon_bitmap_row_bytes
	shl ax, 1
	mul dl
	add di, ax
	mov dx, word ptr _balloon_bitmap_row_bytes
	mov cx, word ptr [bp+0Ch]
	sub dx, cx
	lds si, dword ptr [bp]
	mov bx, 10h
	cld
L0096:
	push cx
	lodsb
	rep stosb
	pop cx
	add di, dx
	dec bx
	jne L0096
	pop di
	pop si
	pop ds
	pop es
	pop bp
	retf
_CopyCharRep	endp

; Moves a font image into the balloon mask at the requested pixel origin, combining each source
; scanline with the destination mask. The recorded static call path contains no S/R draw or
; SaveRec write.
_MoveTextToBalloon	proc	far
	push bp
	mov bp, sp
	add bp, 6
	push es
	push ds
	push si
	push di
	mov ax, DGROUP
	mov ds, ax
	les di, dword ptr [bp+4]
	mov ax, word ptr es:[di]
	add di, 2
	shr ax, 1
	shr ax, 1
	shr ax, 1
	mov word ptr _balloon_bitmap_row_bytes, ax
	add di, 2
	mov ax, word ptr [bp+8]
	add di, ax
	mov ax, word ptr [bp+0Ah]
	mov dx, word ptr _balloon_bitmap_row_bytes
	shl ax, 1
	mul dl
	add di, ax
	mov dx, word ptr _balloon_bitmap_row_bytes
	lds si, dword ptr [bp]
	mov cx, word ptr [si]
	add cx, 7
	shr cx, 1
	shr cx, 1
	shr cx, 1
	add si, 2
	mov bx, word ptr [si]
	add si, 2
	shl dx, 1
	sub dx, cx
	lds si, dword ptr [si]
	cld
L00FD:
	push cx
L00FE:
	lodsb
	xor al, 0FFh
	stosb
	loop L00FE
	pop cx
	add di, dx
	dec bx
	jne L00FD
	pop di
	pop si
	pop ds
	pop es
	pop bp
	retf
_MoveTextToBalloon	endp

; Expands a monochrome mask into the Tandy balloon pixel representation and records the mask width
; and row count in per-call scratch bytes. The recorded static call path contains no S/R draw or
; SaveRec write.
_MaskMono2Tandy	proc	far
	push bp
	mov bp, sp
	add bp, 6
	push es
	push ds
	push si
	push di
	les di, dword ptr [bp+4]
	mov ax, word ptr es:[di]
	add di, 2
	add ax, 7
	shr ax, 1
	shr ax, 1
	shr ax, 1
	mov byte ptr _balloon_mask_width_bytes, al
	mov ax, word ptr es:[di]
	add di, 2
	mov byte ptr _balloon_mask_height_rows, al
	push di
	mov bl, byte ptr _balloon_mask_width_bytes
	shl bl, 1
	shl bl, 1
	mul bl
	mov cx, ax
	mov ax, 0
	rep stosb
	pop di
	mov bl, byte ptr _balloon_mask_width_bytes
	xor bh, bh
	dec di
	mov cl, 7
	mov dh, byte ptr _balloon_mask_height_rows
	mov ch, byte ptr _balloon_mask_width_bytes
	mov ah, byte ptr _balloon_mask_width_bytes
	lds si, dword ptr [bp]
	add si, 4
L0166:
	mov al, byte ptr [si]
	shr al, cl
	and al, 1
	mov dl, byte ptr [bx+si]
	shr dl, cl
	and dl, 1
	je L017E
	sub al, 1
	xor al, 0Fh
	and al, 0Fh
	jmp L0180
L017E:
	mov al, 0Dh
L0180:
	test cl, 1
	je L018E
	shl al, 1
	shl al, 1
	shl al, 1
	shl al, 1
	inc di
L018E:
	or byte ptr es:[di], al
	dec cl
	jge L0166
	mov cl, 7
	inc si
	dec ch
	jne L0166
	add si, bx
	mov ch, ah
	dec dh
	jne L0166
	pop di
	pop si
	pop ds
	pop es
	pop bp
	retf
_MaskMono2Tandy	endp

; Swaps n bytes between two far memory ranges; balloon construction uses it to reorder adjacent
; bitmap rows. The recorded static call path contains no S/R draw or SaveRec write.
_exchange	proc	far
	push bp
	mov bp, sp
	push si
	push di
	push ds
	mov cx, word ptr [bp+0Eh]
	les di, dword ptr [bp+6]
	lds si, dword ptr [bp+0Ah]
L01B9:
	lodsb
	mov ah, byte ptr es:[di]
	stosb
	mov byte ptr [si-1], ah
	loop L01B9
	pop ds
	pop di
	pop si
	pop bp
	retf
_exchange	endp

BALLOON_TEXT	ends
	end
