; Builds monochrome small map representations. Its four assembly entries belong to the same
; display family as the monochrome screen driver.
; File name and folder are ours, inferred from the DOS routines or storage defined here.
; DOS: overlay section 1 (S01); segment 328E; complete original translation unit.
; Windows: _TEXT, from recorded function pairs in the Windows symbol inventory. This is outside
; the six named application groups.
; Build profile: masm510; /Mx.

_DATA	segment word public 'DATA'
	extrn	_mono_minimap_pattern_data:byte
_DATA	ends
DGROUP	group	_DATA

S01B_TEXT	segment word public 'CODE'
	assume	cs:S01B_TEXT, ds:DGROUP

	public	_WindowsMono_MakeTable4x4a
	public	_WindowsMono_MakeTable4x4b
	public	_WindowsMono_MakeTable2x2a
	public	_WindowsMono_MakeTable2x2b

; Reads use _mono_minimap_pattern_data + 8*row + (selector & 7) + lane.
; The 584-byte Win16 payload does not establish a DOS tail extent.
_WindowsMono_MakeTable4x4a	proc	far
	push bp
	mov bp, sp
	push si
	push di
	push ds
	mov bx, word ptr [bp+0Eh]
	and bx, 7
	add bx, offset DGROUP:_mono_minimap_pattern_data
	lds si, dword ptr [bp+6]
	les di, dword ptr [bp+0Ah]
	mov cx, 40h
L0023:
	xor ah, ah
	lodsb
	shl ax, 1
	shl ax, 1
	shl ax, 1
	add bx, ax
	mov dl, byte ptr ss:[bx]
	and dl, 0F0h
	mov byte ptr es:[di], dl
	mov dl, byte ptr ss:[bx+1]
	and dl, 0F0h
	mov byte ptr es:[di+40h], dl
	mov dl, byte ptr ss:[bx+2]
	and dl, 0F0h
	mov byte ptr es:[di+80h], dl
	mov dl, byte ptr ss:[bx+3]
	and dl, 0F0h
	mov byte ptr es:[di+0C0h], dl
	sub bx, ax
	xor ah, ah
	lodsb
	shl ax, 1
	shl ax, 1
	shl ax, 1
	add bx, ax
	mov dl, byte ptr ss:[bx]
	and dl, 0Fh
	or byte ptr es:[di], dl
	mov dl, byte ptr ss:[bx+1]
	and dl, 0Fh
	or byte ptr es:[di+40h], dl
	mov dl, byte ptr ss:[bx+2]
	and dl, 0Fh
	or byte ptr es:[di+80h], dl
	mov dl, byte ptr ss:[bx+3]
	and dl, 0Fh
	or byte ptr es:[di+0C0h], dl
	sub bx, ax
	inc di
	loop L0023
	pop ds
	pop di
	pop si
	pop bp
	retf
_WindowsMono_MakeTable4x4a	endp

; Builds a monochrome minimap conversion table for the pixel grouping encoded by this entry. The
; recorded static call path contains no S/R draw or SaveRec write.
_WindowsMono_MakeTable4x4b	proc	far
	push bp
	mov bp, sp
	push si
	push di
	push ds
	mov bx, word ptr [bp+10h]
	and bx, 7
	add bx, offset DGROUP:_mono_minimap_pattern_data
	lds si, dword ptr [bp+6]
	les di, dword ptr [bp+0Ah]
	mov cx, 20h
L00B6:
	xor ah, ah
	lodsb
	shl ax, 1
	shl ax, 1
	shl ax, 1
	add bx, ax
	mov dl, byte ptr ss:[bx]
	and dl, 0F0h
	mov byte ptr es:[di], dl
	mov dl, byte ptr ss:[bx+1]
	and dl, 0F0h
	mov byte ptr es:[di+20h], dl
	mov dl, byte ptr ss:[bx+2]
	and dl, 0F0h
	mov byte ptr es:[di+40h], dl
	mov dl, byte ptr ss:[bx+3]
	and dl, 0F0h
	mov byte ptr es:[di+60h], dl
	sub bx, ax
	xor ah, ah
	lodsb
	shl ax, 1
	shl ax, 1
	shl ax, 1
	add bx, ax
	mov dl, byte ptr ss:[bx]
	and dl, 0Fh
	or byte ptr es:[di], dl
	mov dl, byte ptr ss:[bx+1]
	and dl, 0Fh
	or byte ptr es:[di+20h], dl
	mov dl, byte ptr ss:[bx+2]
	and dl, 0Fh
	or byte ptr es:[di+40h], dl
	mov dl, byte ptr ss:[bx+3]
	and dl, 0Fh
	or byte ptr es:[di+60h], dl
	sub bx, ax
	inc di
	loop L00B6
	pop ds
	pop di
	pop si
	pop bp
	retf
_WindowsMono_MakeTable4x4b	endp

; Builds a monochrome minimap conversion table for the pixel grouping encoded by this entry. The
; recorded static call path contains no S/R draw or SaveRec write.
_WindowsMono_MakeTable2x2a	proc	far
	push bp
	mov bp, sp
	push si
	push di
	push ds
	mov bx, word ptr [bp+0Eh]
	and bx, 7
	add bx, offset DGROUP:_mono_minimap_pattern_data
	lds si, dword ptr [bp+6]
	les di, dword ptr [bp+0Ah]
	mov cx, 20h
L0145:
	xor ah, ah
	lodsb
	shl ax, 1
	shl ax, 1
	shl ax, 1
	add bx, ax
	mov dl, byte ptr ss:[bx]
	and dl, 0C0h
	mov byte ptr es:[di], dl
	mov dl, byte ptr ss:[bx+1]
	and dl, 0C0h
	mov byte ptr es:[di+20h], dl
	sub bx, ax
	xor ah, ah
	lodsb
	shl ax, 1
	shl ax, 1
	shl ax, 1
	add bx, ax
	mov dl, byte ptr ss:[bx]
	and dl, 30h
	or byte ptr es:[di], dl
	mov dl, byte ptr ss:[bx+1]
	and dl, 30h
	or byte ptr es:[di+20h], dl
	sub bx, ax
	xor ah, ah
	lodsb
	shl ax, 1
	shl ax, 1
	shl ax, 1
	add bx, ax
	mov dl, byte ptr ss:[bx]
	and dl, 0Ch
	or byte ptr es:[di], dl
	mov dl, byte ptr ss:[bx+1]
	and dl, 0Ch
	or byte ptr es:[di+20h], dl
	sub bx, ax
	xor ah, ah
	lodsb
	shl ax, 1
	shl ax, 1
	shl ax, 1
	add bx, ax
	mov dl, byte ptr ss:[bx]
	and dl, 3
	or byte ptr es:[di], dl
	mov dl, byte ptr ss:[bx+1]
	and dl, 3
	or byte ptr es:[di+20h], dl
	sub bx, ax
	inc di
	dec cx
	je L01D0
	jmp L0145
L01D0:
	pop ds
	pop di
	pop si
	pop bp
	retf
_WindowsMono_MakeTable2x2a	endp

; Builds a monochrome minimap conversion table for the pixel grouping encoded by this entry. The
; recorded static call path contains no S/R draw or SaveRec write.
_WindowsMono_MakeTable2x2b	proc	far
	push bp
	mov bp, sp
	push si
	push di
	push ds
	mov bx, word ptr [bp+0Eh]
	and bx, 7
	add bx, offset DGROUP:_mono_minimap_pattern_data
	lds si, dword ptr [bp+6]
	les di, dword ptr [bp+0Ah]
	mov cx, 10h
L01EE:
	xor ah, ah
	lodsb
	shl ax, 1
	shl ax, 1
	shl ax, 1
	add bx, ax
	mov dl, byte ptr ss:[bx]
	and dl, 0C0h
	mov byte ptr es:[di], dl
	mov dl, byte ptr ss:[bx+1]
	and dl, 0C0h
	mov byte ptr es:[di+10h], dl
	sub bx, ax
	xor ah, ah
	lodsb
	shl ax, 1
	shl ax, 1
	shl ax, 1
	add bx, ax
	mov dl, byte ptr ss:[bx]
	and dl, 30h
	or byte ptr es:[di], dl
	mov dl, byte ptr ss:[bx+1]
	and dl, 30h
	or byte ptr es:[di+10h], dl
	sub bx, ax
	xor ah, ah
	lodsb
	shl ax, 1
	shl ax, 1
	shl ax, 1
	add bx, ax
	mov dl, byte ptr ss:[bx]
	and dl, 0Ch
	or byte ptr es:[di], dl
	mov dl, byte ptr ss:[bx+1]
	and dl, 0Ch
	or byte ptr es:[di+10h], dl
	sub bx, ax
	xor ah, ah
	lodsb
	shl ax, 1
	shl ax, 1
	shl ax, 1
	add bx, ax
	mov dl, byte ptr ss:[bx]
	and dl, 3
	or byte ptr es:[di], dl
	mov dl, byte ptr ss:[bx+1]
	and dl, 3
	or byte ptr es:[di+10h], dl
	sub bx, ax
	inc di
	dec cx
	je L0279
	jmp L01EE
L0279:
	pop ds
	pop di
	pop si
	pop bp
	retf
_WindowsMono_MakeTable2x2b	endp

S01B_TEXT	ends
	end
