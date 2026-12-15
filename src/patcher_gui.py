# -*- coding: utf-8 -*-
"""Tkinter GUI installer for IL-2 Sturmovik 1946 Chinese Patch (also dispatches CLI flags)."""
import os
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import patch_engine as pe
import patcher_cli


class PatcherApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title('《IL-2 Sturmovik 1946》汉化补丁安装器（无本体版）')
        self.root.geometry('680x470')
        self.root.minsize(620, 430)

        self.busy = False
        self.dir_var = tk.StringVar()
        self.status_var = tk.StringVar(value='请选择《IL-2 Sturmovik 1946》游戏根目录')
        self.prog_var = tk.IntVar(value=0)
        self.prog_text_var = tk.StringVar(value='就绪')

        self._build_ui()
        found = pe.detect_game_dirs()
        if found:
            self.dir_var.set(found[0])
            self._append_log(f'自动检测到游戏目录：{found[0]}')
        self._refresh_status()

    def _build_ui(self) -> None:
        pad = {'padx': 12, 'pady': 6}

        header = ttk.Frame(self.root)
        header.pack(fill='x', **pad)
        ttk.Label(
            header,
            text='《IL-2 Sturmovik 1946》简体中文汉化补丁',
            font=('Microsoft YaHei UI', 13, 'bold'),
        ).pack(anchor='w')
        ttk.Label(
            header,
            text='纯本地增量修补（不含游戏本体文件） · 内置 Noto Sans SC 开源字体子集（SIL OFL 1.1）',
            foreground='#555555',
        ).pack(anchor='w', pady=(2, 0))

        dir_frame = ttk.LabelFrame(self.root, text='游戏根目录（含 files.SFS 与 il2fb.exe）')
        dir_frame.pack(fill='x', **pad)
        row = ttk.Frame(dir_frame)
        row.pack(fill='x', padx=8, pady=8)
        entry = ttk.Entry(row, textvariable=self.dir_var)
        entry.pack(side='left', fill='x', expand=True, padx=(0, 8))
        entry.bind('<FocusOut>', lambda _e: self._refresh_status())
        ttk.Button(row, text='浏览...', command=self._browse_dir).pack(side='right')
        ttk.Label(dir_frame, textvariable=self.status_var, foreground='#1f4e79').pack(anchor='w', padx=8, pady=(0, 6))

        btn_frame = ttk.Frame(self.root)
        btn_frame.pack(fill='x', **pad)
        self.btn_install = ttk.Button(btn_frame, text='一键安装 / 更新汉化', command=self._on_install)
        self.btn_install.pack(side='left', padx=(0, 10))
        self.btn_uninstall = ttk.Button(btn_frame, text='一键还原英文原版', command=self._on_uninstall)
        self.btn_uninstall.pack(side='left')

        prog_frame = ttk.Frame(self.root)
        prog_frame.pack(fill='x', **pad)
        self.pbar = ttk.Progressbar(prog_frame, maximum=100, variable=self.prog_var)
        self.pbar.pack(fill='x')
        ttk.Label(prog_frame, textvariable=self.prog_text_var, foreground='#444444').pack(anchor='w', pady=(2, 0))

        log_frame = ttk.LabelFrame(self.root, text='执行日志')
        log_frame.pack(fill='both', expand=True, **pad)
        self.log_text = tk.Text(log_frame, height=12, state='disabled', wrap='word', font=('Consolas', 9))
        scroll = ttk.Scrollbar(log_frame, command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        self.log_text.pack(side='left', fill='both', expand=True, padx=4, pady=4)

    def _browse_dir(self) -> None:
        d = filedialog.askdirectory(title='选择 IL-2 Sturmovik 1946 游戏根目录')
        if d:
            self.dir_var.set(os.path.normpath(d))
            self._refresh_status()

    def _refresh_status(self) -> None:
        gdir = self.dir_var.get().strip()
        if not gdir:
            self.status_var.set('状态：尚未选择游戏目录')
            return
        ok, reason = pe.validate_game_dir(gdir)
        if not ok:
            self.status_var.set(f'状态：{reason}')
            return
        st = pe.get_install_status(gdir)
        if st == 'installed':
            self.status_var.set('状态：已检测到 zh_backup 原版备份（当前已安装汉化，可重新应用或还原）')
        else:
            self.status_var.set('状态：原版游戏目录校验通过（未安装汉化，安装前将自动备份至 zh_backup）')

    def _append_log(self, msg: str) -> None:
        self.log_text.configure(state='normal')
        self.log_text.insert('end', msg + '\n')
        self.log_text.see('end')
        self.log_text.configure(state='disabled')

    def _set_busy(self, flag: bool) -> None:
        self.busy = flag
        state = 'disabled' if flag else 'normal'
        self.btn_install.configure(state=state)
        self.btn_uninstall.configure(state=state)

    def _on_install(self) -> None:
        if self.busy:
            return
        gdir = self.dir_var.get().strip()
        ok, reason = pe.validate_game_dir(gdir)
        if not ok:
            messagebox.showerror('目录无效', reason)
            return
        self._set_busy(True)
        self.prog_var.set(0)

        def worker():
            store = None
            try:
                store = pe.PayloadStore()
                res = pe.install_patch(
                    gdir,
                    store,
                    log_cb=lambda m: self.root.after(0, self._append_log, m),
                    progress_cb=lambda p, t: self.root.after(0, self._update_prog, p, t),
                )
                self.root.after(
                    0,
                    lambda: (
                        self._refresh_status(),
                        messagebox.showinfo(
                            '安装完成',
                            f'汉化补丁安装成功！\n\n'
                            f'修补松散文件：{res["loose_patched"]} 个\n'
                            f'修补 SFS 文本：{res["sfs_text_patched"]} 个\n'
                            f'新 files.SFS：{res["sfs_size"]:,} 字节\n\n'
                            f'原版文件已安全备份在 zh_backup 文件夹。',
                        ),
                    ),
                )
            except Exception as exc:
                self.root.after(0, lambda e=str(exc): (self._append_log(f'错误：{e}'), messagebox.showerror('安装失败', e)))
            finally:
                if store is not None:
                    store.close()
                self.root.after(0, self._set_busy, False)

        threading.Thread(target=worker, daemon=True).start()

    def _on_uninstall(self) -> None:
        if self.busy:
            return
        gdir = self.dir_var.get().strip()
        if not gdir or not os.path.isdir(gdir):
            messagebox.showerror('目录无效', '请先选择有效的游戏目录。')
            return
        if not messagebox.askyesno('确认还原', '确定要从 zh_backup 恢复英文原版文件并清理备份吗？'):
            return
        self._set_busy(True)
        self.prog_var.set(0)

        def worker():
            try:
                res = pe.uninstall_patch(
                    gdir,
                    log_cb=lambda m: self.root.after(0, self._append_log, m),
                    progress_cb=lambda p, t: self.root.after(0, self._update_prog, p, t),
                    remove_backup=True,
                )
                self.root.after(
                    0,
                    lambda: (
                        self._refresh_status(),
                        messagebox.showinfo('还原完成', f'已成功还原 {res["restored"]} 个原版文件。'),
                    ),
                )
            except Exception as exc:
                self.root.after(0, lambda e=str(exc): (self._append_log(f'错误：{e}'), messagebox.showerror('还原失败', e)))
            finally:
                self.root.after(0, self._set_busy, False)

        threading.Thread(target=worker, daemon=True).start()

    def _update_prog(self, pct: int, label: str) -> None:
        self.prog_var.set(pct)
        if label:
            self.prog_text_var.set(label)


def main() -> int:
    if len(sys.argv) > 1:
        return patcher_cli.main(sys.argv[1:])
    root = tk.Tk()
    PatcherApp(root)
    root.mainloop()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
