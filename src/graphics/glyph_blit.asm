; Blits bit aligned glyphs between far bitmaps using OR operations. It also clears the
; destination byte buffer.
; File name and folder are ours, inferred from the DOS routines or storage defined here.
; DOS: resident code; segment 2650; complete original translation unit.
; Windows: SIMTWO, from recorded function pairs in the Windows symbol inventory.
; Build profile: masm510; /Mx.
;
; Root code frame 2650, linear 26506-26627.
; Genuine assembly: 'add bp,6' argument frames, BP reused as a loop counter, lodsw/xchg/shl/shr
; bit shifting with xchg ch,cl, xlat, rep stosw with 'adc di,-1' odd-byte fix, a mask table in the
; code segment, push es; push ds; push si; push di saves (MSC saves DI first, rule ASM-2).

_DATA	segment word public 'DATA'
	public	_source_bitmap_width, _dest_bitmap_width, _glyph_edge_masks
; glyph_blit derives this from the source far pointer, reloads DS from it and
; advances it when the source row crosses a segment boundary. DOS:
; root:2650:000F DrawChar.
_glyph_source_segment		dw	0		; source, destination segment
; glyph_blit derives this from the destination far pointer, reloads ES from it
; and updates it when advancing destination rows. DOS: root:2650:000F
; DrawChar.
_glyph_destination_segment		dw	0
; Source row stride in bytes (despite the historical width name).
; The glyph blitter adds it to SI after each row; initialized zero.
_source_bitmap_width	dw	0		; source, destination row bytes (set by module 25E7)
; Destination row stride in bytes. The glyph blitter adds it to DI
; after each row; initialized zero.
_dest_bitmap_width	dw	0
		dw	0		; not referenced
; glyph_blit stores the clipped height from DX here and reloads DX before
; iterating rows. DOS: root:2650:000F DrawChar.
_glyph_remaining_rows		dw	0		; row count
; Eight immutable high-bit tail masks, indexed by residual pixel
; count 0..7 in the planar sprite path: FF,80,C0,E0,F0,F8,FC,FE.
; Zero residue keeps all eight bits.
_glyph_edge_masks label byte
		db	0FFh, 80h, 0C0h, 0E0h, 0F0h, 0F8h, 0FCh, 0FEh	; not referenced (edge masks)
_DATA	ends
DGROUP	group	_DATA

BLIT_TEXT	segment word public 'CODE'
	assume	cs:BLIT_TEXT, ds:DGROUP

	public	_DrawChar
	public	_ClearBuffer

LeftMasks	db	0, 80h, 0C0h, 0E0h, 0F0h, 0F8h, 0FCh, 0FEh, 0FFh
; Copies one 8?16 glyph mask into the balloon character buffer at the supplied cell coordinates.
; The recorded static call path contains no S/R draw or SaveRec write.
_DrawChar	proc	far
	push bp
	mov bp, sp
	add bp, 6
	push es
	push ds
	push si
	push di
	mov ax, DGROUP
	mov ds, ax
	mov cx, 3
	mov bx, word ptr [bp+0Ch]
	mov al, bl
	and al, 7
	mov si, bx
	shr si, cl
	mov dx, word ptr [bp+0Eh]
	mov ah, dl
	and ah, 7
	mov di, dx
	shr di, cl
	inc cx
	mov bx, ax
	les ax, dword ptr [bp]
	shr ax, cl
	mov word ptr _glyph_source_segment, es
	add word ptr _glyph_source_segment, ax
	mov ax, word ptr [bp]
	and ax, 0Fh
	add si, ax
	les ax, dword ptr [bp+4]
	shr ax, cl
	mov word ptr _glyph_destination_segment, es
	add word ptr _glyph_destination_segment, ax
	mov ax, word ptr [bp+4]
	and ax, 0Fh
	add di, ax
	mov cx, bx
	mov bx, word ptr [bp+8]
	mov bp, word ptr [bp+0Ah]
	mov dx, bx
	shr dx, 1
	shr dx, 1
	shr dx, 1
	mov word ptr _glyph_remaining_rows, dx
L0079:
	push si
	push di
	mov dx, word ptr _glyph_remaining_rows
	mov es, word ptr _glyph_destination_segment
	mov ds, word ptr _glyph_source_segment
	or dx, dx
	je L00A2
L008B:
	lodsw
	xchg ah, al
	shl ax, cl
	xor al, al
	xchg cl, ch
	shr ax, cl
	xchg cl, ch
	xchg ah, al
	or word ptr es:[di], ax
	inc di
	dec si
	dec dx
	jne L008B
L00A2:
	mov ax, bx
	and ax, 7
	je L00CA
	mov dx, bx
	mov bx, offset LeftMasks
	xlat byte ptr cs:[bx]
	mov bx, dx
	xor dx, dx
	mov dh, al
	lodsw
	xchg ah, al
	shl ax, cl
	xor al, al
	xchg cl, ch
	and ax, dx
	shr ax, cl
	xchg cl, ch
	xchg ah, al
	or word ptr es:[di], ax
L00CA:
	pop di
	pop si
	dec bp
	je L0101
	mov ax, DGROUP
	mov ds, ax
	add si, word ptr _source_bitmap_width
	add di, word ptr _dest_bitmap_width
	mov ax, si
	and si, 0Fh
	shr ax, 1
	shr ax, 1
	shr ax, 1
	shr ax, 1
	add word ptr _glyph_source_segment, ax
	mov ax, di
	and di, 0Fh
	shr ax, 1
	shr ax, 1
	shr ax, 1
	shr ax, 1
	add word ptr _glyph_destination_segment, ax
	jmp L0079
L0101:
	pop di
	pop si
	pop ds
	pop es
	pop bp
	retf
_DrawChar	endp

; Clears the requested number of bytes at a far buffer address. The recorded static call path
; contains no S/R draw or SaveRec write.
_ClearBuffer	proc	far
	push bp
	mov bp, sp
	add bp, 6
	push es
	push ds
	push si
	push di
	les di, dword ptr [bp]
	mov cx, word ptr [bp+4]
	xor ax, ax
	shr cx, 1
	rep stosw
	adc di, -1
	stosb
	pop di
	pop si
	pop ds
	pop es
	pop bp
	retf
_ClearBuffer	endp

BLIT_TEXT	ends
	end
