; Final set() arguments, after the original game-shift clamps, before packing.
; All positions stay in source samples/lines; never multiply game offsets.
 org PATCH_BASE
output_profile:
 movem.l d0-d7/a0-a6,-(sp)
 lea 60(sp),a3 ; original return address, then bottom/top/end/left/key/index/buffer
 tst.l 24(a5) ; interlace: unchanged
 bne output_done
 tst.l 8(a5) ; NTSC / JS aspect correction: unchanged (including NTSC50)
 bne output_done
 cmp.l #4,12(a5)
 bne check_pal5
 tst.l 28(a5) ; Only PAL timing gets the full-height-game 5x window.
 bne output_done
 bra explicit_crop
check_pal5:
 cmp.l #5,12(a5)
 beq explicit_crop
 cmp.l #6,12(a5)
 bne output_done
explicit_crop:
 ; Square PAL60 uses the NTSC timing records too; keep it in this translation.
 ; No-argument resets stay intact; PAL4 changes only for the 1200p group.
 move.l -44(a4),a6 ; E runtime's dos.library base
 lea profile_name(pc),a0
 move.l a0,d1
 lea -16(sp),sp
 move.l sp,d2
 moveq #16,d3
 move.l #256,d4 ; GVF_GLOBAL_ONLY: ENV:, written/restored by setup
 jsr -906(a6) ; GetVar
 cmp.l #4,d0
 blt profile_unavailable
 move.l (sp),d0
 lea 16(sp),sp
 cmp.l #'1200',d0
 beq group_1200
 cmp.l #'1280',d0
 beq group_1200
 cmp.l #4,12(a5)
 beq output_done
 cmp.l #'1600',d0
 beq height_200
 cmp.l #'1440',d0
 bne output_done
 move.l #240,d4
 cmp.l #180,-4(a5)
 bne change_height
 move.l #180,d4 ; existing optional PAL6 tight crop maps to exact 8x
 bra change_height
group_1200:
 cmp.l #4,12(a5)
 bne height_200
 move.l #240,d4 ; 384x240 lowres -> exact 1920x1200 at 5x
 add.l #32,16(a3) ; trim eight lowres columns at each side of the 400-wide reset
 sub.l #32,12(a3)
 bra change_height
height_200:
 move.l #200,d4
change_height:
 move.l -4(a5),d0 ; original 270/216/180-line envelope
 sub.l d4,d0
 asr.l #1,d0
 add.l 8(a3),d0 ; preserve the center of the already-clamped game window
 bpl nonnegative_top
 moveq #0,d0
nonnegative_top:
 move.l 20(a3),d2 ; timing key
 moveq #12,d1
 lsr.l d1,d2
 and.l #4095,d2 ; raw frame height
 move.l d2,d1
 sub.l d4,d1
 subq.l #1,d1 ; bottom must retain relative (negative) end semantics
 cmp.l d1,d0
 ble valid_top
 move.l d1,d0
valid_top:
 move.l d0,8(a3)
 add.l d4,d0
 sub.l d2,d0
 move.l d0,4(a3)
 bra output_done
profile_unavailable:
 lea 16(sp),sp
output_done:
 movem.l (sp)+,d0-d7/a0-a6
 bra.w $454 ; original native record writer; retain its call frame
profile_name: dc.b 'AVSResolutionSetup',0
 even
 cnop 0,4
 dc.b 'AVSOUT01'
 dc.l ORIGINAL_SIZE
