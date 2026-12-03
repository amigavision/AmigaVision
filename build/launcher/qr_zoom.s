; Included by global_search.s. No allocations or graphics from another task.
; QR IFFs are bounded one-plane ILBM, raw or ByteRun1.
zoom_actions:
 movem.l d1-d7/a0-a6,-(sp)
 lea zoom_state(pc),a3
 move.l 64(a3),d0
 btst #20,d0 ; JPB_BUTTON_GREEN, the unused fourth CD32 face button
 beq zoom_green_released
 tst.l 68(a3)
 bne zoom_check_key
 move.l #1,68(a3)
 bra zoom_toggle
zoom_green_released:
 clr.l 68(a3)
zoom_check_key:
 lea state(pc),a0
 move.l 8(a0),d0
 cmp.l #$0c,d0 ; main =/+ key (shift does not change its raw code)
 beq zoom_key
 cmp.l #$5e,d0 ; numeric keypad +
 beq zoom_key
 clr.l 4(a3)
 tst.l (a3)
 beq zoom_pass
 cmp.l #1,d6
 blo zoom_idle
 cmp.l #9,d6
 bhi zoom_idle
 bsr zoom_leave_view ; clear the zoom before normal entry navigation
 bra zoom_pass
zoom_idle:
 cmp.l #1,(a3)
 bne zoom_pass
 move.l 8(a3),a0
 move.l 12(a0),a0
 move.l a0,-(sp)
 pea 8.w ; query the worker through IPC, not the unrelated master object
 pea 0.w
 move.l (a0),a1
 move.l 12(a1),a1
 jsr (a1)
 lea 12(sp),sp
 lea zoom_state(pc),a3
 tst.l d0
 bne zoom_pass
 bsr zoom_draw
 lea zoom_state(pc),a3
 move.l #2,(a3)
 bra zoom_pass
zoom_key:
 tst.l 4(a3)
 beq zoom_new_key
 tst.l (a3)
 beq zoom_ignored
 bra zoom_consumed
zoom_new_key:
 move.l #1,4(a3)
zoom_toggle:
 tst.l (a3)
 beq zoom_enable
 bsr zoom_leave_view
 lea zoom_state(pc),a3
 move.l 8(a3),a0
 move.l 12(a0),a0
 move.l a0,-(sp)
 pea 9.w ; invalidate the worker's same-image shortcut before resuming
 pea 0.w
 move.l (a0),a1
 move.l 12(a1),a1
 jsr (a1)
 lea 12(sp),sp
 lea zoom_state(pc),a3
 move.l 8(a3),a0
 move.l (a0),a1
 move.l 20(a1),a1 ; normal load_screenshot resumes helper and cycling
 jsr (a1)
 movem.l (sp)+,d1-d7/a0-a6
 moveq #3,d0 ; caller suppresses its delayed second image and metadata load
 rts
zoom_enable:
 move.l d4,8(a3)
 move.l d4,a0
 moveq #0,d0
 move.w 36(a0),d0
 add.w 42(a0),d0
 move.l 8(a0),a0
 move.l 20(a0),a0
 lsl.l #2,d0
 move.l (a0,d0.l),a0
 cmp.l #2,8(a0)
 bne zoom_ignored
 pea zoom_path(pc)
 pea zoom_suffix(pc)
 move.l d4,a0
 move.l (a0),a1
 move.l 24(a1),a1
 jsr (a1)
 addq.l #8,sp
 bsr zoom_read
 tst.l d0
 beq zoom_ignored
 bsr zoom_geometry
 tst.l d0
 beq zoom_ignored
 lea zoom_state(pc),a3
 move.l 8(a3),a0
 move.l 4(a0),a0
 move.w 64(a0),12(a3)
 clr.w 64(a0) ; shared config, also stops legacy med-res slideshow scheduling
 move.l #1,(a3)
 bsr cancel_image
 bra zoom_consumed
zoom_pass:
 movem.l (sp)+,d1-d7/a0-a6
 moveq #0,d0
 rts
zoom_consumed:
 movem.l (sp)+,d1-d7/a0-a6
 moveq #1,d0
 rts
zoom_ignored:
 movem.l (sp)+,d1-d7/a0-a6
 moveq #2,d0 ; preserve the main thumbnail timer when no QR exists
 rts

zoom_leave_view:
 lea zoom_state(pc),a3
 cmp.l #2,(a3)
 bne zoom_restore
 bsr zoom_clear_frame
zoom_restore:
 lea zoom_state(pc),a0
 tst.l (a0)
 beq zoom_restored
 move.l 8(a0),a1
 move.l 4(a1),a1
 move.w 12(a0),64(a1)
 clr.l (a0)
zoom_restored:
 rts

zoom_read:
 pea zoom_path(pc)
 bsr.w $9fce
 addq.l #4,sp
 tst.l d0
 ble zoom_invalid
 cmp.l #8192,d0
 bhi zoom_invalid
 move.l d0,d7
 lea zoom_path(pc),a0
 move.l a0,d1
 move.l #1005,d2
 move.l -44(a4),a6
 jsr -30(a6)
 move.l d0,d6
 beq zoom_invalid
 move.l d6,d1
 lea zoom_file(pc),a0
 move.l a0,d2
 move.l d7,d3
 jsr -42(a6)
 move.l d0,d5
 move.l d6,d1
 jsr -36(a6)
 cmp.l d7,d5
 bne zoom_invalid
 lea zoom_file(pc),a0
 cmp.l #'FORM',(a0)
 bne zoom_invalid
 cmp.l #'ILBM',8(a0)
 bne zoom_invalid
 cmp.l #12,d7
 blo zoom_invalid
 move.l 4(a0),d0
 addq.l #8,d0
 bcs zoom_invalid
 cmp.l d7,d0
 bhi zoom_invalid
 move.l a0,a2
 adda.l d0,a2
 lea 12(a0),a0
 lea zoom_state(pc),a3
 clr.l 16(a3)
 clr.l 20(a3)
 clr.l 28(a3)
zoom_chunk:
 move.l a2,d0
 sub.l a0,d0
 cmp.l #8,d0
 blo zoom_decode
 move.l (a0)+,d4
 move.l (a0)+,d5
 subq.l #8,d0
 cmp.l d0,d5
 bhi zoom_invalid
 cmp.l #'BMHD',d4
 bne zoom_not_header
 cmp.l #20,d5
 blo zoom_invalid
 cmp.b #1,8(a0)
 bne zoom_invalid
 tst.b 9(a0) ; no mask plane
 bne zoom_invalid
 moveq #0,d0
 move.w (a0),d0
 beq zoom_invalid
 cmp.l #64,d0
 bhi zoom_invalid
 move.l d0,16(a3)
 moveq #0,d0
 move.w 2(a0),d0
 beq zoom_invalid
 cmp.l #64,d0
 bhi zoom_invalid
 move.l d0,20(a3)
 moveq #0,d0
 move.b 10(a0),d0
 cmp.l #1,d0
 bhi zoom_invalid
 move.l d0,24(a3)
zoom_not_header:
 cmp.l #'BODY',d4
 bne zoom_next_chunk
 move.l a0,28(a3)
 move.l d5,32(a3)
zoom_next_chunk:
 move.l d5,d0
 addq.l #1,d0
 and.l #$fffffffe,d0
 adda.l d0,a0
 cmpa.l a2,a0
 bhi zoom_invalid
 bra zoom_chunk
zoom_decode:
 tst.l 16(a3)
 beq zoom_invalid
 tst.l 20(a3)
 beq zoom_invalid
 tst.l 28(a3)
 beq zoom_invalid
 move.l 16(a3),d0
 add.l #15,d0
 lsr.l #4,d0
 add.l d0,d0
 move.l d0,36(a3)
 mulu.w 22(a3),d0 ; height, low word of long at +20
 move.l d0,d7
 lea zoom_plane(pc),a1
 move.l 28(a3),a0
 move.l a0,a2
 adda.l 32(a3),a2
 tst.l 24(a3)
 bne zoom_rle
 cmp.l 32(a3),d7
 bhi zoom_invalid
 subq.l #1,d7
zoom_raw_copy:
 move.b (a0)+,(a1)+
 dbra d7,zoom_raw_copy
 bra zoom_valid
zoom_rle:
 tst.l d7
 beq zoom_valid
 cmpa.l a2,a0
 bhs zoom_invalid
 moveq #0,d0
 move.b (a0)+,d0
 cmp.b #128,d0
 beq zoom_rle
 bhi zoom_repeat
 addq.l #1,d0
 cmp.l d7,d0
 bhi zoom_invalid
 move.l a2,d1
 sub.l a0,d1
 cmp.l d1,d0
 bhi zoom_invalid
 sub.l d0,d7
 subq.l #1,d0
zoom_literal:
 move.b (a0)+,(a1)+
 dbra d0,zoom_literal
 bra zoom_rle
zoom_repeat:
 move.l #257,d1
 sub.l d0,d1
 cmp.l d7,d1
 bhi zoom_invalid
 cmpa.l a2,a0
 bhs zoom_invalid
 sub.l d1,d7
 move.b (a0)+,d0
 subq.l #1,d1
zoom_repeat_byte:
 move.b d0,(a1)+
 dbra d1,zoom_repeat_byte
 bra zoom_rle
zoom_valid:
 moveq #1,d0
 rts
zoom_invalid:
 moveq #0,d0
 rts

zoom_geometry:
 lea zoom_state(pc),a3
 move.l 8(a3),a0
 move.l 4(a0),a1
 moveq #0,d0
 move.w 38(a1),d0
 move.l #640,d1
 sub.l d0,d1
 move.l d1,40(a3) ; thumbnail width
 moveq #0,d0
 move.w 40(a1),d0
 move.l d0,44(a3)
 move.l #280,48(a3)
 move.l #8,52(a3)
 move.l 20(a0),a0
 cmp.w #10,20(a0)
 bhs zoom_hires_fit
 move.l #128,48(a3)
 move.l 40(a3),d0
 divu.w 18(a3),d0
 and.l #$ffff,d0
 move.l d0,52(a3)
 move.l 48(a3),d0
 divu.w 22(a3),d0
 and.l #$ffff,d0
 cmp.l 52(a3),d0
 bhs zoom_cap_scale
 move.l d0,52(a3)
zoom_cap_scale:
 cmp.l #8,52(a3)
 bls zoom_hires_fit
 move.l #8,52(a3)
zoom_hires_fit:
 tst.l 52(a3)
 beq zoom_invalid
 move.l 16(a3),d0
 mulu.w 54(a3),d0
 cmp.l 40(a3),d0
 bhi zoom_invalid
 move.l 40(a3),d1
 sub.l d0,d1
 lsr.l #1,d1
 move.l 8(a3),a0
 move.l 4(a0),a0
 add.w 38(a0),d1
 move.l d1,56(a3)
 move.l 20(a3),d0
 mulu.w 54(a3),d0
 cmp.l 48(a3),d0
 bhi zoom_invalid
 move.l 48(a3),d1
 sub.l d0,d1
 lsr.l #1,d1
 add.l 44(a3),d1
 move.l d1,60(a3)
 bra zoom_valid

zoom_clear_frame:
 lea zoom_state(pc),a3
 move.l 8(a3),a2
 move.l 16(a2),a1
 move.l 4(a1),a0
 moveq #0,d1
 move.b 5(a0),d1
 moveq #1,d0
 lsl.l d1,d0
 subq.l #2,d0
 move.l -52(a4),a6
 jsr -342(a6)
 move.l 4(a2),a0
 moveq #0,d0
 move.w 38(a0),d0
 move.l 44(a3),d1
 move.l #639,d2
 move.l d1,d3
 add.l 48(a3),d3
 subq.l #1,d3
 move.l 16(a2),a1
 jsr -306(a6) ; clears thumbnail, original QR and its caption together
 jsr -228(a6)
 rts
zoom_draw:
 bsr zoom_clear_frame
 move.l 16(a2),a1
 move.l 4(a1),a0
 cmp.b #4,5(a0)
 beq zoom_ecs_pen
 move.l #244,d0
 move.l 20(a2),a0
 cmp.w #10,20(a0)
 bhs zoom_set_pen
 move.l #246,d0 ; fixed med-res skin cyan; pen 240 is normally black
 bra zoom_set_pen
zoom_ecs_pen:
 moveq #13,d0
zoom_set_pen:
 move.l 16(a2),a1
 jsr -342(a6)
 moveq #0,d4
zoom_row:
 moveq #0,d5
zoom_col:
 move.l d4,d0
 mulu.w 38(a3),d0
 move.l d5,d1
 lsr.l #3,d1
 add.l d1,d0
 lea zoom_plane(pc),a0
 moveq #7,d1
 move.l d5,d2
 and.l #7,d2
 sub.l d2,d1
 btst d1,(a0,d0.l)
 beq zoom_next_col
 move.l d5,d0
 mulu.w 54(a3),d0
 add.l 56(a3),d0
 move.l d4,d1
 mulu.w 54(a3),d1
 add.l 60(a3),d1
 move.l d0,d2
 add.l 52(a3),d2
 subq.l #1,d2
 move.l d1,d3
 add.l 52(a3),d3
 subq.l #1,d3
 move.l 16(a2),a1
 jsr -306(a6)
zoom_next_col:
 addq.l #1,d5
 cmp.l 16(a3),d5
 blo zoom_col
 addq.l #1,d4
 cmp.l 20(a3),d4
 blo zoom_row
 jsr -228(a6)
 rts
 cnop 0,4
zoom_state: dcb.l 18,0 ; mode,latch,menu,saved delay,width,height,compression,body,len,stride,geometry
zoom_suffix: dc.b '-QR.iff',0
 even
 dc.w 511,0
zoom_path: dcb.b 512,0
zoom_plane: dcb.b 512,0
 dcb.b 16,0 ; guard padding keeps the file buffer separate from decode storage
zoom_file: dcb.b 8192,0
 even
