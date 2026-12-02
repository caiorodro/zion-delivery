"""Peças visuais reaproveitáveis da interface lite. Deliberadamente
não reaproveita style/zControls.py (a biblioteca antiga): aqui tudo
deriva da mesma escala/paleta de lite/theme.py, pra parecer uma
interface desenhada de um jeito só, não uma colagem de componentes com
cor/raio/sombra cada um no seu canto."""

import flet as ft

from lite import theme


def pill(texto: str, cor: str, cor_fundo: str = None) -> ft.Container:
    """Selo pequeno e arredondado -- origem do pedido, status."""
    return ft.Container(
        content=ft.Text(
            texto,
            font_family=theme.FONT_BODY,
            size=11,
            weight=ft.FontWeight.W_600,
            color=cor,
        ),
        bgcolor=cor_fundo or theme.SURFACE_RAISED,
        padding=ft.padding.symmetric(horizontal=8, vertical=3),
        border_radius=theme.RADIUS_PILL,
    )


def primary_button(texto: str, on_click=None, icon: str = None, expand=False, disabled=False) -> ft.ElevatedButton:
    return ft.ElevatedButton(
        text=texto,
        icon=icon,
        on_click=on_click,
        disabled=disabled,
        expand=expand,
        style=ft.ButtonStyle(
            bgcolor={ft.ControlState.DEFAULT: theme.SIGNAL, ft.ControlState.DISABLED: theme.SURFACE_RAISED},
            color={ft.ControlState.DEFAULT: '#1A1208', ft.ControlState.DISABLED: theme.INK_FAINT},
            text_style=ft.TextStyle(font_family=theme.FONT_BODY, weight=ft.FontWeight.W_600, size=13),
            shape=ft.RoundedRectangleBorder(radius=theme.RADIUS_SM),
            elevation=0,
            padding=ft.padding.symmetric(horizontal=16, vertical=12),
        ),
    )


def ghost_button(texto: str, on_click=None, icon: str = None, expand=False) -> ft.OutlinedButton:
    return ft.OutlinedButton(
        text=texto,
        icon=icon,
        on_click=on_click,
        expand=expand,
        style=ft.ButtonStyle(
            color=theme.INK,
            side=ft.BorderSide(1, theme.BORDER),
            text_style=ft.TextStyle(font_family=theme.FONT_BODY, weight=ft.FontWeight.W_500, size=13),
            shape=ft.RoundedRectangleBorder(radius=theme.RADIUS_SM),
            padding=ft.padding.symmetric(horizontal=16, vertical=12),
        ),
    )


def icon_button(icon: str, tooltip: str = '', on_click=None, cor: str = None) -> ft.IconButton:
    return ft.IconButton(
        icon=icon,
        tooltip=tooltip,
        on_click=on_click,
        icon_color=cor or theme.INK_DIM,
        icon_size=18,
        style=ft.ButtonStyle(
            shape=ft.RoundedRectangleBorder(radius=theme.RADIUS_SM),
        ),
    )


def card(content: ft.Control, padding: int = theme.SPACE_LG) -> ft.Container:
    return ft.Container(
        content=content,
        bgcolor=theme.SURFACE,
        border=ft.border.all(1, theme.BORDER),
        border_radius=theme.RADIUS_MD,
        padding=padding,
    )


def text_field(label_text: str, value: str = '', password: bool = False, width=None, on_change=None, on_submit=None) -> ft.TextField:
    return ft.TextField(
        label=label_text,
        value=value,
        password=password,
        can_reveal_password=password,
        width=width,
        on_change=on_change,
        on_submit=on_submit,
        color=theme.INK,
        label_style=ft.TextStyle(color=theme.INK_DIM, font_family=theme.FONT_BODY),
        text_style=ft.TextStyle(color=theme.INK, font_family=theme.FONT_BODY),
        bgcolor=theme.SURFACE_RAISED,
        border_color=theme.BORDER,
        focused_border_color=theme.SIGNAL,
        border_radius=theme.RADIUS_SM,
        cursor_color=theme.SIGNAL,
    )


def dropdown(label_text: str, options: list, value=None, width=None, on_change=None) -> ft.Dropdown:
    return ft.Dropdown(
        label=label_text,
        options=options,
        value=value,
        width=width,
        on_change=on_change,
        color=theme.INK,
        label_style=ft.TextStyle(color=theme.INK_DIM, font_family=theme.FONT_BODY),
        bgcolor=theme.SURFACE_RAISED,
        border_color=theme.BORDER,
        focused_border_color=theme.SIGNAL,
        border_radius=theme.RADIUS_SM,
    )


def snack(page: ft.Page, texto: str, erro: bool = False):
    page.open(
        ft.SnackBar(
            content=ft.Text(texto, color=theme.INK, font_family=theme.FONT_BODY),
            bgcolor=theme.STATUS_CANCELADO if erro else theme.SURFACE_RAISED,
            duration=3500 if erro else 2200,
        )
    )


def loading_overlay(visible: bool = False) -> ft.Container:
    return ft.Container(
        content=ft.ProgressRing(color=theme.SIGNAL, width=28, height=28, stroke_width=3),
        alignment=ft.alignment.center,
        visible=visible,
    )
