import json
import pandas as pd
import time
import re
import os
import schedule
from playwright.sync_api import sync_playwright
from playwright_stealth.stealth import Stealth

def extract_table_data(page, parent_selector):
    results = []
    try:
        page.wait_for_selector(f"{parent_selector} tr", timeout=5000)
        rows = page.locator(f"{parent_selector} tr").all()
        for row in rows:
            cols = row.locator("td").all_text_contents()
            clean_cols = [c.strip() for c in cols if c.strip()]
            if clean_cols:
                results.append(clean_cols)
    except Exception:
        pass
    return results


def download_task(page, url, category_name, title, settings):
    """单个抓取任务"""
    task_start = time.time()
    save_folder = settings['save_folder']
    max_pages = settings['max_pages']
    
    print(f"🚀 任务启动: {category_name} -> {title}")
    
    if not os.path.exists(save_folder):
        os.makedirs(save_folder)

    try:
        page.goto(url, wait_until="domcontentloaded", timeout=60000)
        
        # 1. 抓取表头
        headers = []
        try:
            page.wait_for_selector("tr th", timeout=5000)
            header_elements = page.locator("tr th").all()
            headers = [h.inner_text().strip().split('\n')[0] for h in header_elements if h.inner_text().strip()]
        except Exception:
            pass

        # 2. 确定分页逻辑
        pagination_span = page.get_by_text(re.compile(r"共\d+页"))
        tbody_selector ="#list"
        new_data = []
        if pagination_span.count() > 0:
            text = pagination_span.inner_text()
            total_pages = re.search(r'\d+', text)
            pages_to_run = min(total_pages, max_pages) 
            for current_page in range(1, pages_to_run + 1):
                page_data = extract_table_data(page, tbody_selector)
                new_data.extend(page_data)
                if current_page < pages_to_run:
                    next_button = page.get_by_role("link", name="下一页")
                    if next_button.is_visible():
                        next_button.click()
                        page.wait_for_function(
                            f"document.querySelector('{tbody_selector}').getAttribute('currentpage') == '{current_page + 1}'",
                            timeout=10000
                        )
                        time.sleep(1.5) # 稍微增加延迟，保护网站
                    else:
                        break
        else:
            page_data = extract_table_data(page,tbody_selector)
            new_data.extend(page_data)
        # 3. 去重与保存
        if new_data:
            filename = f"{category_name}_{title}.csv"
            save_path = os.path.join(save_folder, filename)
            df_new = pd.DataFrame(new_data)
            df_new['更新时间'] = pd.Timestamp.now()
            
            if headers and len(headers) == df_new.shape[1]:
                df_new.columns = headers

            if os.path.exists(save_path):
                try:
                    df_old = pd.read_csv(save_path)
                    df_final = pd.concat([df_new, df_old], ignore_index=True)
                    before_count = len(df_final)
                    df_final.drop_duplicates(subset=['项目编号'], keep='first', inplace=True)
                    print(f"🔄 去重完成：移除 {before_count - len(df_final)} 条重复项")
                except Exception as e:
                    print(f"⚠️ 读取旧文件失败，执行覆盖保存: {e}")
                    df_final = df_new
            else:
                df_final = df_new
                print(f"🆕 创建新文件")

            df_final.to_csv(save_path, index=False, encoding="utf-8-sig")
            print(f"✅ 耗时: {time.time() - task_start:.2f}s | 总数据量: {len(df_final)}")
        else:
            print(f"❌ 页面无信息: [{title}]")

    except Exception as e:
        print(f"⚠️ [{title}] 异常: {e}")
###def extract_from_table():
    df = pd.read_csv(r'')
def run_all_jobs(settings):
    """一轮完整的自动化任务"""
    total_start_time = time.time()
    try:
        with open(settings['config_file'], 'r', encoding='utf-8') as f:
            config = json.load(f)
    except Exception as e:
        print(f"❌ 配置文件读取失败: {e}")
        return

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=settings['headless']) 
        context = browser.new_context(user_agent=settings['user_agent'])
        page = context.new_page()
        Stealth().apply_stealth_sync(page)

        for key in config:
            category_info = config[key]
            for item in category_info['items']:
                download_task(page, item['url'], category_info['name'], item['title'], settings)
                time.sleep(settings['request_delay']) 

        browser.close()

    duration = time.time() - total_start_time
    print("\n" + "="*50)
    print(f"✨ 本轮结束 | 总耗时：{duration // 60:.0f}分 {duration % 60:.2f}秒")
    print("="*50 + "\n")

    
def main():
    settings = {
        "max_pages": 8,                   # 每次抓取的最大页数
        "interval_minutes": 30,           # 定时任务间隔（分钟）
        "save_folder": "北京产权交易所数据库",   # 保存文件夹
        "config_file": r"-\configs\cbex_config.json",     # 配置文件名
        "headless": False,                # 是否隐藏浏览器窗口
        "request_delay": 2,               # 不同任务间的冷却时间（秒）
        "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    }
    run_all_jobs(settings)

if __name__ == "__main__":
    main()