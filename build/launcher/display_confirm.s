; Confirm the actual 31kHz display, with a timed safe fallback to 15kHz.
; Build: vasm -m68000 -Fhunkexe -o avs-display-confirm display_confirm.s
start:
 movem.l d2-d7/a2-a6,-(sp)
 suba.l a4,a4
 suba.l a5,a5
 suba.l a2,a2
 moveq #-1,d6
 move.l 4.w,a6
 lea dos_name(pc),a1
 moveq #0,d0
 jsr -552(a6)
 move.l d0,a4
 tst.l d0
 beq finish
 lea intuition_name(pc),a1
 moveq #39,d0 ; SA_LikeWorkbench is supported from V39.
 jsr -552(a6)
 move.l d0,a5
 tst.l d0
 beq output_answer
 lea lowlevel_name(pc),a1
 moveq #37,d0
 jsr -552(a6)
 move.l d0,a2 ; optional: mouse/standard requester keys remain usable
 bsr load_dialog_font
 move.l a5,a6
 suba.l a0,a0
 lea screen_tags(pc),a1
 bsr center_screen ; Use the launcher's centered DBLPAL viewport and clip.
 lea screen_ptr(pc),a0
 move.l d0,(a0)
 tst.l d0
 beq fallback
 lea window_screen(pc),a0
 move.l d0,(a0)
 suba.l a0,a0
 lea window_tags(pc),a1
 jsr -606(a6)
 lea window_ptr(pc),a0
 move.l d0,(a0)
 tst.l d0
 beq fallback
 move.l d0,a0
 lea easy(pc),a1
 suba.l a3,a3
 moveq #0,d0
 jsr -594(a6)
 move.l d0,d7
 cmp.l #1,d0
 bls fallback
 ; EasyRequest centers relative to its parent. Also explicitly center the
 ; resulting window inside our 640x432 bitmap, independent of OS defaults.
 move.l d7,a0
 moveq #0,d0
 move.w 8(a0),d0 ; Window.Width
 neg.l d0
 add.l #640,d0
 asr.l #1,d0
 move.w 4(a0),d1 ; Window.LeftEdge
 ext.l d1
 sub.l d1,d0
 moveq #0,d1
 move.w 10(a0),d1 ; Window.Height
 neg.l d1
 add.l #432,d1
 asr.l #1,d1
 move.w 6(a0),d2 ; Window.TopEdge
 ext.l d2
 sub.l d2,d1
 jsr -168(a6) ; MoveWindow (relative deltas)
 move.w #750,d3 ; 750 * Delay(2) = 30 seconds (DOS ticks are 50 Hz)
 moveq #0,d2 ; filter transient controller button detection
 moveq #0,d4 ; controller must be released before a press can confirm
 moveq #0,d5 ; keyboard must be released too
poll:
 move.l a5,a6
 move.l d7,a0
 suba.l a1,a1
 moveq #0,d0
 jsr -600(a6)
 tst.l d0
 bpl confirmed ; the single OK gadget may return zero
 move.l a2,d0
 beq pause
 move.l a2,a6
 moveq #1,d0
 jsr -30(a6)
 move.l d0,d1
 and.l #$f0000000,d1
 cmp.l #$10000000,d1
 beq buttons
 cmp.l #$30000000,d1
 beq buttons
 moveq #0,d0
buttons:
 and.l #$00fe0000,d0
 beq released
 tst.l d4
 beq keyboard
 addq.w #1,d2
 cmp.w #3,d2
 bhs confirmed
 bra keyboard
released:
 moveq #1,d4
 moveq #0,d2
keyboard:
 jsr -48(a6)
 and.l #$ffff,d0
 cmp.l #$40,d0 ; space
 beq key_pressed
 cmp.l #$44,d0 ; return
 beq key_pressed
 cmp.l #$43,d0 ; numeric keypad enter
 beq key_pressed
 moveq #1,d5
 bra pause
key_pressed:
 tst.l d5
 bne confirmed
pause:
 move.l a4,a6
 moveq #2,d1
 jsr -198(a6)
 subq.w #1,d3
 bne poll
 moveq #15,d6
 bra close_request
confirmed:
 moveq #31,d6
close_request:
 move.l a5,a6
 move.l d7,a0
 jsr -372(a6)
fallback:
 cmp.l #31,d6
 beq close_test_screen
 moveq #15,d6
close_test_screen:
 move.l a5,a6
 move.l window_ptr(pc),d0
 beq close_test_display
 move.l d0,a0
 jsr -72(a6)
close_test_display:
 move.l screen_ptr(pc),d0
 beq output_answer
 move.l d0,a0
 jsr -66(a6)
output_answer:
 cmp.l #31,d6
 beq output_31
 lea answer_15(pc),a0
 bra write_answer
output_31:
 lea answer_31(pc),a0
write_answer:
 move.l a0,d2
 move.l a4,a6
 jsr -60(a6) ; Output, inherited stdout can be captured by Execute
 move.l d0,d1
 moveq #3,d3
 jsr -48(a6) ; Write
finish:
 bsr close_dialog_font
 move.l 4.w,a6
 move.l a2,d0
 beq close_intuition
 move.l a2,a1
 jsr -414(a6)
close_intuition:
 move.l a5,d0
 beq close_dos
 move.l a5,a1
 jsr -414(a6)
close_dos:
 move.l a4,d0
 beq done
 move.l a4,a1
 jsr -414(a6)
done:
 movem.l (sp)+,d2-d7/a2-a6
 moveq #0,d0
 rts
; Use AV-Base's Small/14 font without replacing global font preferences.
; Preload the disk font so Intuition's SA_Font can find it through OpenFont.
load_dialog_font:
 move.l 4.w,a6
 lea graphics_name(pc),a1
 moveq #0,d0
 jsr -552(a6)
 lea graphics_ptr(pc),a0
 move.l d0,(a0)
 beq font_ready
 lea diskfont_name(pc),a1
 moveq #0,d0
 jsr -552(a6)
 lea diskfont_ptr(pc),a0
 move.l d0,(a0)
 beq font_ready
 move.l d0,a6
 lea font_attr(pc),a0
 jsr -30(a6) ; OpenDiskFont
 lea font_ptr(pc),a0
 move.l d0,(a0)
 beq font_ready
 lea font_tag(pc),a0
 move.l #$8000002b,(a0) ; SA_Font; otherwise TAG_IGNORE keeps the OS fallback
font_ready:
 rts
close_dialog_font:
 move.l font_ptr(pc),d0
 beq close_diskfont
 move.l graphics_ptr(pc),a6
 move.l d0,a1
 jsr -78(a6) ; CloseFont, after the screen has released its reference
close_diskfont:
 move.l 4.w,a6
 move.l diskfont_ptr(pc),d0
 beq close_graphics
 move.l d0,a1
 jsr -414(a6)
close_graphics:
 move.l graphics_ptr(pc),d0
 beq font_closed
 move.l d0,a1
 jsr -414(a6)
font_closed:
 rts
screen_tags:
 dc.l $80000023,640,$80000024,432
 dc.l $80000047,1 ; SA_LikeWorkbench: inherit OS palette, pens, font and depth.
 dc.l $80000032,$000a9004 ; Same tag layout and mode as the launcher.
font_tag:
 dc.l 1,font_attr ; TAG_IGNORE until the font is successfully loaded
 dc.l 0,0
window_tags:
 dc.l $80000070
window_screen: dc.l 0 ; WA_CustomScreen
 dc.l $80000066,640,$80000067,432 ; Parent covers the visible bitmap.
 dc.l 0,0
screen_ptr: dc.l 0
window_ptr: dc.l 0
graphics_ptr: dc.l 0
diskfont_ptr: dc.l 0
font_ptr: dc.l 0
font_attr: dc.l font_name
 dc.w 14
 dc.b 0,$42 ; normal style, diskfont/designed flags
easy: dc.l 20,0,title,body,gadgets
title: dc.b 'Confirm Display Visibility',0
body:
 dc.b 'If you can see this on the displays you intend to use',10
 dc.b 'AmigaVision with, press a button on your controller,',10
 dc.b 'press space or return on your keyboard, or select',10
 dc.b '"Yes, I can see this" with your mouse.',10,10
 dc.b 'If not, 15kHz CRT mode continues in 30 seconds.',0
gadgets: dc.b 'Yes, I can see this',0
dos_name: dc.b 'dos.library',0
intuition_name: dc.b 'intuition.library',0
lowlevel_name: dc.b 'lowlevel.library',0
graphics_name: dc.b 'graphics.library',0
diskfont_name: dc.b 'diskfont.library',0
font_name: dc.b 'Small.font',0
answer_15: dc.b '15',10
answer_31: dc.b '31',10
 even
 include "build/launcher/screen_center.s"
