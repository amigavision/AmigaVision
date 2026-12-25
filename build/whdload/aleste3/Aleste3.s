; Aleste 3 - experimental adapter for the supplied ggaleste3.adf.
; Assemble: vasm -m68000 -Fhunkexe -I<WHDLoad Include> -I<NDK Include> ...
; The game is kept in Disk.1; its own ZX0 depacker is used at runtime.
        include "whdload.i"

_base:
        SLAVE_HEADER
        dc.w    17
        dc.w    WHDLF_NoError|WHDLF_ClearMem
        dc.l    $100000             ; original game/boot uses memory above $b0000
        dc.l    0
        dc.w    _start-_base
        dc.w    0                   ; current directory
        dc.w    0
        dc.b    0,$59               ; F10
        dc.l    0
        dc.w    _name-_base
        dc.w    _copy-_base
        dc.w    _info-_base
        dc.w    0
        dc.l    0
        dc.w    0
        dc.w    0                   ; no configuration gadgets
_name:  dc.b    "Aleste 3",0
_copy:  dc.b    "User-supplied OCS disk",0
_info:  dc.b    "Experimental WHDLoad adapter v0.1",10
        dc.b    "F10 quits. Hardware validation required.",0
        even

_start:
        lea     _resload(pc),a1
        move.l  a0,(a1)
        move.l  a0,a2
        ; Game decompresses data and code repeatedly; keep caches disabled.
        moveq   #0,d0
        move.l  #WCPUF_IC|WCPUF_DC|WCPUF_BC,d1
        jsr     resload_SetCPU(a2)
        ; Bypass the OS-dependent bootblocks. Load their final payload directly.
        move.l  #$400,d0
        move.l  #$ea00,d1
        moveq   #1,d2
        lea     $b0000,a0
        jsr     resload_DiskLoad(a2)
        cmp.l   #$41fa0008,$b0000
        bne     _wrong_version
        cmp.l   #$48e7f020,$b0040
        bne     _wrong_version
        lea     $b016a,a0
        lea     $5a550,a1
        jsr     $b0040              ; original ZX0 depacker
        ; Guard all executable patches before changing any bytes.
        cmp.l   #$4ef90009,$5a550
        bne     _wrong_version
        cmp.w   #$4a9c,$5a554
        bne     _wrong_version
        cmp.l   #$48e77ffe,$93e8a
        bne     _wrong_version
        cmp.l   #$4df900df,$93e8e
        bne     _wrong_version
        cmp.l   #$41fa0008,$94a9c
        bne     _wrong_version
        cmp.l   #$21fc0009,$94b96
        bne     _wrong_version
        cmp.l   #$4c2c006c,$94b9a
        bne     _wrong_version
        ; Single synchronous sector reader: D0.w=sector, D1.w=count, A0=dest.
        move.w  #$4ef9,$93e8a
        lea     _disk_read(pc),a0
        move.l  a0,$93e8c
        ; Replace the installed VBL vector with a wrapper for 68000 quit support.
        lea     _vblank(pc),a0
        move.l  a0,$94b98
        move.l  _resload(pc),a2
        jsr     resload_FlushCache(a2)
        jmp     $94aa6              ; supervisor entry, bypass original TRAP #0

_disk_read:
        movem.l d1-d7/a0-a6,-(sp)
        tst.w   d1
        beq.s   .done
        and.l   #$ffff,d0
        and.l   #$ffff,d1
        lsl.l   #8,d0
        add.l   d0,d0               ; sectors -> bytes
        lsl.l   #8,d1
        add.l   d1,d1
        moveq   #1,d2
        move.l  _resload(pc),a2
        jsr     resload_DiskLoad(a2)
.done:
        movem.l (sp)+,d1-d7/a0-a6
        moveq   #0,d0               ; original reader's success result
        rts

_vblank:
        movem.l d0-d1/a0,-(sp)
        btst    #3,$bfed01          ; CIA-A serial packet pending
        beq.s   .original
        move.b  $bfec01,d0
        ror.b   #1,d0
        not.b   d0
        cmp.b   #$59,d0
        beq     _quit
        ; Acknowledge other keys, so an earlier key cannot block F10.
        bset    #6,$bfee01
        moveq   #3,d0
.line:  move.b  $dff006,d1
.wait:  cmp.b   $dff006,d1
        beq.s   .wait
        dbf     d0,.line
        bclr    #6,$bfee01
.original:
        movem.l (sp)+,d0-d1/a0
        jmp     $94c2c              ; original VBL handler (ends in RTE)
_quit:
        move.l  _resload(pc),a2
        pea     TDREASON_OK.w
        jmp     resload_Abort(a2)
_wrong_version:
        move.l  _resload(pc),a2
        pea     TDREASON_WRONGVER.w
        jmp     resload_Abort(a2)
_resload:
        dc.l    0
