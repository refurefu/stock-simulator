# ... existing code ...
def list_existing_accounts() -> list[str]:
    ensure_data_dir()
    files = sorted(DATA_DIR.glob("*.json"))
    names = [f.stem for f in files]
    return names if names else ["1年A組_1班"]


def create_default_account_data(display_name: str, pin: str = "") -> dict:
    today_str = date.today().isoformat()
    end_str = (date.today() + timedelta(days=DEFAULT_DAYS)).isoformat()
    return {
        "display_name": display_name,
        "pin": pin,
        "initial_cash": INITIAL_CASH,
        "cash": INITIAL_CASH,
        "start_date": today_str,
        "end_date": end_str,
        "portfolio": {},
        "transactions": [],
        "history": [
            {"date": today_str, "total_asset": INITIAL_CASH, "cash": INITIAL_CASH, "stock_value": 0}
        ],
    }


def load_account_data(account_id: str) -> dict:
# ... existing code ...
    # --------------------------------------------------------------------------
    # サイドバー：生徒・班アカウント管理 ＆ 授業期間設定 ＆ バックアップ
    # --------------------------------------------------------------------------
    if "unlocked_accounts" not in st.session_state:
        st.session_state.unlocked_accounts = set()

    with st.sidebar:
        st.header("🏫 授業アカウント・設定")

        existing_accounts = list_existing_accounts()
        if "current_account_id" not in st.session_state:
            st.session_state.current_account_id = existing_accounts[0]

        selected_acc = st.selectbox(
            "生徒・班を選択",
            options=existing_accounts,
            index=existing_accounts.index(st.session_state.current_account_id)
            if st.session_state.current_account_id in existing_accounts
            else 0,
        )
        st.session_state.current_account_id = selected_acc

        with st.expander("➕ 新しい生徒・班を追加する"):
            new_acc_name = st.text_input("新しいクラス・班名", placeholder="例: 1年A組_2班")
            new_acc_pin = st.text_input(
                "暗証番号（数字4桁）",
                max_chars=4,
                type="password",
                placeholder="例: 1234",
                help="班の切り替えや削除時に必要になります",
            )
            if st.button("新規作成して切り替え", use_container_width=True):
                acc_id = sanitize_account_id(new_acc_name)
                if not new_acc_name.strip():
                    st.error("クラス・班名を入力してください。")
                elif not re.fullmatch(r"\d{4}", new_acc_pin):
                    st.error("暗証番号は半角数字4桁で入力してください。")
                elif get_account_path(acc_id).exists():
                    st.error("同じ名前の班がすでに存在します。")
                else:
                    save_account_data(acc_id, create_default_account_data(new_acc_name.strip(), new_acc_pin))
                    st.session_state.unlocked_accounts.add(acc_id)
                    st.session_state.current_account_id = acc_id
                    st.rerun()

        data = load_account_data(st.session_state.current_account_id)
        account_pin = str(data.get("pin", "")).strip()
        is_locked = bool(account_pin) and (st.session_state.current_account_id not in st.session_state.unlocked_accounts)

        if is_locked:
            st.warning("🔒 ロック中のためメニューを非表示にしています。右側の画面で暗証番号を入力してください。")
        else:
            if account_pin:
                if st.button("🔒 この班をロックする", use_container_width=True):
                    st.session_state.unlocked_accounts.discard(st.session_state.current_account_id)
                    st.rerun()
            else:
                with st.expander("🔑 暗証番号（4桁）を新しく設定"):
                    set_pin_val = st.text_input("数字4桁を入力", max_chars=4, type="password", key="set_new_pin")
                    if st.button("暗証番号を保存", use_container_width=True):
                        if re.fullmatch(r"\d{4}", set_pin_val):
                            data["pin"] = set_pin_val
                            save_account_data(st.session_state.current_account_id, data)
                            st.session_state.unlocked_accounts.add(st.session_state.current_account_id)
                            st.success("暗証番号を設定しました！")
                            st.rerun()
                        else:
                            st.error("半角数字4桁で入力してください。")

            st.divider()
            st.subheader("💾 データの保存・復元（重要）")
# ... existing code ...
            with st.expander("📂 保存したJSONから復元する"):
                uploaded_backup = st.file_uploader("バックアップJSONを選択", type=["json"], key="backup_uploader")
                if uploaded_backup is not None:
                    if st.button("このファイルでデータを復元", type="primary", use_container_width=True):
                        try:
                            restored = json.loads(uploaded_backup.getvalue().decode("utf-8"))
                            if isinstance(restored, dict) and "cash" in restored and "portfolio" in restored:
                                disp = restored.get("display_name") or st.session_state.current_account_id
                                acc_id = sanitize_account_id(disp)
                                save_account_data(acc_id, restored)
                                st.session_state.unlocked_accounts.add(acc_id)
                                st.session_state.current_account_id = acc_id
                                st.success("データを復元しました！")
                                st.rerun()
                            else:
                                st.error("有効なバックアップファイルではありません。")
                        except Exception as e:
                            st.error(f"読み込みに失敗しました: {e}")

            st.divider()
# ... existing code ...
            with st.expander("⚠️ データ初期化・班の削除"):
                st.caption("初期資金500万円・取引履歴ゼロの状態に戻します。")
                reset_pin_input = st.text_input(
                    "確認用：暗証番号（4桁）",
                    max_chars=4,
                    type="password",
                    key=f"reset_pin_{st.session_state.current_account_id}",
                ) if account_pin else ""
                if st.button("この班のデータをリセット", type="secondary", use_container_width=True):
                    if account_pin and reset_pin_input != account_pin:
                        st.error("暗証番号が一致しません。")
                    else:
                        fresh = create_default_account_data(data["display_name"], account_pin)
                        save_account_data(st.session_state.current_account_id, fresh)
                        st.toast("データをリセットしました。", icon="🔄")
                        st.rerun()

                st.markdown("---")
                st.caption("間違えて作成した班や不要になった班をリストから完全に削除します。")
                confirm_delete = st.checkbox(
                    f"「{data['display_name']}」を完全に削除する",
                    key=f"confirm_del_{st.session_state.current_account_id}",
                )
                del_pin_input = st.text_input(
                    "削除用：暗証番号（4桁）を入力",
                    max_chars=4,
                    type="password",
                    key=f"del_pin_{st.session_state.current_account_id}",
                ) if account_pin else ""
                if st.button(
                    "🗑️ この班を削除する",
                    type="primary",
                    disabled=not confirm_delete,
                    use_container_width=True,
                ):
                    if account_pin and del_pin_input != account_pin:
                        st.error("暗証番号が一致しないため削除できません。")
                    else:
                        st.session_state.unlocked_accounts.discard(st.session_state.current_account_id)
                        delete_account_data(st.session_state.current_account_id)
                        remaining_accounts = list_existing_accounts()
                        st.session_state.current_account_id = remaining_accounts[0]
                        st.toast("班を削除しました。", icon="🗑️")
                        st.rerun()

    # ロック中の場合はメイン画面にパスワード認証画面のみを表示して保護する
    if is_locked:
        st.title(f"🔒 {data['display_name']} のアカウント認証")
        st.info("他の班からの誤操作・いたずら防止のため、班の作成時に設定した **4桁の暗証番号** を入力してください。")
        col_auth, _ = st.columns([1, 1.5])
        with col_auth:
            with st.form(key=f"unlock_form_{st.session_state.current_account_id}"):
                entered_pin = st.text_input("暗証番号（数字4桁）", max_chars=4, type="password")
                submitted = st.form_submit_button("🔓 ロックを解除して開く", type="primary", use_container_width=True)
                if submitted:
                    if entered_pin == account_pin:
                        st.session_state.unlocked_accounts.add(st.session_state.current_account_id)
                        st.rerun()
                    else:
                        st.error("暗証番号が違います。正しい数字4桁を入力してください。")
        return

    # --------------------------------------------------------------------------
    # 保有銘柄の最新株価評価 ＆ 上部ダッシュボード
    # --------------------------------------------------------------------------
# ... existing code ...
