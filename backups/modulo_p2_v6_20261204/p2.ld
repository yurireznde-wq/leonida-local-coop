/* Imagem ligada em 0 e relocada na hora (como o LeonidaMenu). Codigo e dados no
   mesmo bloco rwx alocado no jogo; so exporta p2_tick e g_p2. */
ENTRY(p2_tick)
SECTIONS
{
  . = 0;
  .text   : { *(.text .text.*) }
  .rodata : { *(.rodata .rodata.*) }
  .data.rel.ro : { *(.data.rel.ro .data.rel.ro.*) }
  .got    : { *(.got .got.plt) }
  .dynamic : { *(.dynamic) }
  .dynsym : { *(.dynsym) }
  .dynstr : { *(.dynstr) }
  .rela.dyn : { *(.rela.dyn .rela.*) }
  .data   : { *(.data .data.*) }
  .bss    : { *(.bss .bss.*) *(COMMON) }
  /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
