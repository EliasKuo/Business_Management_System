
import streamlit as st
import pandas as pd
from database import SessionLocal, Product

st.set_page_config(page_title="商品管理", page_icon="📦", layout="wide")

st.title("📦 商品管理")

db = SessionLocal()

try:
    # 取得商品資料
    products = db.query(Product).order_by(Product.id).all()

    # 新增商品
    st.subheader("新增商品")

    with st.form("add_product_form"):
        name = st.text_input("商品名稱")
        category = st.text_input("商品分類")

        col1, col2 = st.columns(2)

        with col1:
            unit = st.selectbox(
                "計量單位",
                ["個", "件", "包", "箱", "瓶", "罐"]
            )
            cost_price = st.number_input(
                "成本價格", min_value=0.0, step=1.0
            )

        with col2:
            sale_price = st.number_input(
                "銷售價格", min_value=0.0, step=1.0
            )
            min_stock = st.number_input(
                "最低庫存警戒值", min_value=0, step=1
            )

        submitted = st.form_submit_button("新增商品")

        if submitted:
            if not name.strip():
                st.error("請輸入商品名稱")
            else:
                product = Product(
                    name=name.strip(),
                    category=category.strip(),
                    unit=unit,
                    cost_price=cost_price,
                    sale_price=sale_price,
                    min_stock=min_stock
                )

                db.add(product)
                db.commit()
                st.success("商品新增成功！")
                st.rerun()

    st.divider()

    # 商品清單
    st.subheader("目前商品清單")

    if products:
        product_data = [
            {
                "編號": p.id,
                "商品名稱": p.name,
                "分類": p.category,
                "單位": p.unit,
                "成本價格": p.cost_price,
                "銷售價格": p.sale_price,
                "最低庫存警戒值": p.min_stock
            }
            for p in products
        ]

        st.dataframe(
            pd.DataFrame(product_data),
            use_container_width=True,
            hide_index=True
        )

        st.caption(f"目前共有 {len(products)} 項商品")

        st.divider()

        # 修改商品
        st.subheader("✏️ 修改商品")

        selected_id = st.selectbox(
            "選擇要修改的商品",
            [p.id for p in products],
            format_func=lambda pid: next(
                f"{p.name}（編號：{p.id}）"
                for p in products if p.id == pid
            )
        )

        selected_product = db.get(Product, selected_id)

        with st.form("edit_product_form"):
            edit_name = st.text_input(
                "商品名稱",
                value=selected_product.name
            )
            edit_category = st.text_input(
                "商品分類",
                value=selected_product.category or ""
            )

            col1, col2 = st.columns(2)

            with col1:
                edit_unit = st.selectbox(
                    "計量單位",
                    ["個", "件", "包", "箱", "公斤", "公升"],
                    index=(
                        ["個", "件", "包", "箱", "公斤", "公升"].index(
                            selected_product.unit
                        )
                        if selected_product.unit in
                        ["個", "件", "包", "箱", "公斤", "公升"]
                        else 0
                    )
                )

                edit_cost = st.number_input(
                    "成本價格",
                    min_value=0.0,
                    value=float(selected_product.cost_price or 0),
                    step=1.0
                )

            with col2:
                edit_sale = st.number_input(
                    "銷售價格",
                    min_value=0.0,
                    value=float(selected_product.sale_price or 0),
                    step=1.0
                )

                edit_min_stock = st.number_input(
                    "最低庫存警戒值",
                    min_value=0,
                    value=int(selected_product.min_stock or 0),
                    step=1
                )

            update = st.form_submit_button("儲存修改")

            if update:
                if not edit_name.strip():
                    st.error("商品名稱不能空白")
                else:
                    selected_product.name = edit_name.strip()
                    selected_product.category = edit_category.strip()
                    selected_product.unit = edit_unit
                    selected_product.cost_price = edit_cost
                    selected_product.sale_price = edit_sale
                    selected_product.min_stock = edit_min_stock

                    db.commit()
                    st.success("商品修改成功！")
                    st.rerun()

        st.divider()

        # 刪除商品
        st.subheader("🗑️ 刪除商品")

        confirm_delete = st.checkbox(
            f"我確定要刪除「{selected_product.name}」"
        )

        if st.button(
            "刪除選中的商品",
            type="primary",
            disabled=not confirm_delete
        ):
            db.delete(selected_product)
            db.commit()
            st.success("商品已刪除！")
            st.rerun()

    else:
        st.info("目前沒有商品資料。")

except Exception as e:
    db.rollback()
    st.error(f"操作發生錯誤：{e}")

finally:
    db.close()
