
import os
import threading
from http.server import SimpleHTTPRequestHandler
from socketserver import TCPServer

import discord
from discord import app_commands
from dotenv import load_dotenv

# ----------------------------
# Render Web Service용 Keep-Alive HTTP 서버
# ----------------------------
def keep_alive():
    """
    Render 무료 Web Service는 포트 바인딩을 요구합니다.
    Discord 봇은 포트를 열 필요가 없지만, 간단한 HTTP 서버를
    백그라운드로 띄워서 포트 스캔을 통과하도록 합니다.
    """
    port = int(os.environ.get("PORT", 8080))
    handler = SimpleHTTPRequestHandler
    # 일부 플랫폼에서 재시작 시 포트 바인딩 에러가 날 수 있어 allow_reuse_address 설정
    TCPServer.allow_reuse_address = True
    try:
        with TCPServer(("", port), handler) as httpd:
            print(f"[keep_alive] HTTP server listening on port {port}")
            httpd.serve_forever()
    except Exception as e:
        # 포트 바인딩 실패해도 봇은 동작 가능하므로 치명적 에러로 취급하지 않음
        print(f"[keep_alive] Failed to start HTTP server on port {port}: {e}")

# 별도 데몬 스레드로 HTTP 서버 실행
threading.Thread(target=keep_alive, daemon=True).start()

# ----------------------------
# .env 로드 및 기본 설정
# ----------------------------
load_dotenv()

BOT_TOKEN = os.getenv('BOT_TOKEN')
SERVER_ID = int(os.getenv('SERVER_ID', '0'))

# ----------------------------
# 안전 응답 유틸
# ----------------------------
async def safe_respond(interaction: discord.Interaction, content: str = None, embed: discord.Embed = None, ephemeral: bool = True):
    """상호작용 응답을 안전하게 수행 (defer 후 followup)."""
    try:
        if not interaction.response.is_done():
            await interaction.response.defer(ephemeral=ephemeral)
        await interaction.followup.send(content=content, embed=embed, ephemeral=ephemeral)
    except Exception as e:
        print(f"[safe_respond] Failed: {e}")

# ----------------------------
# 뷰 & 모달
# ----------------------------
class LetterButtonView(discord.ui.View):
    """익명 편지 쓰기 진입 버튼 (영구 뷰)."""
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="익명 편지 쓰기 💌",
        style=discord.ButtonStyle.primary,
        custom_id="persistent_view:letter_button"
    )
    async def letter_button_callback(self, interaction: discord.Interaction, button: discord.ui.Button):
        try:
            # 수신자 선택용 에페메랄 뷰
            view = RecipientSelectView()
            embed = discord.Embed(
                title="💌 수신자 선택",
                description="편지를 보낼 상대를 선택한 후, 아래 '편지 작성 ✍️' 버튼을 눌러 내용을 입력하세요.",
                color=discord.Color.blurple()
            )
            await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
        except Exception as e:
            print(f"[letter_button_callback] Error: {e}")
            await safe_respond(interaction, content="😥 수신자 선택 창을 띄우는 중 오류가 발생했어요.")

class RecipientSelect(discord.ui.UserSelect):
    """수신자 선택 Select 메뉴."""
    def __init__(self):
        super().__init__(placeholder="편지를 받을 사람을 선택하세요.", min_values=1, max_values=1)

    async def callback(self, interaction: discord.Interaction):
        try:
            target_user = self.values[0]

            if target_user.id == interaction.user.id:
                await safe_respond(interaction, content="😥 자기 자신에게는 편지를 보낼 수 없어요.")
                return
            if target_user.bot:
                await safe_respond(interaction, content="😥 봇에게는 편지를 보낼 수 없어요.")
                return

            # 선택 결과를 뷰에 저장
            self.view.selected_user_id = target_user.id
            await safe_respond(interaction, content=f"✅ 수신자 선택 완료: {target_user.mention}\n이제 '편지 작성 ✍️' 버튼을 눌러주세요.")
        except Exception as e:
            print(f"[RecipientSelect.callback] Error: {e}")
            await safe_respond(interaction, content=f"😥 선택 처리 중 오류가 발생했습니다: {e}")

class RecipientSelectView(discord.ui.View):
    """에페메랄로 띄우는 수신자 선택 뷰 + 편지 작성 버튼."""
    def __init__(self):
        super().__init__(timeout=180)  # 3분
        self.selected_user_id: int | None = None
        self.add_item(RecipientSelect())

    @discord.ui.button(label="편지 작성 ✍️", style=discord.ButtonStyle.primary)
    async def open_letter_modal(self, interaction: discord.Interaction, button: discord.ui.Button):
        try:
            if not self.selected_user_id:
                await safe_respond(interaction, content="😥 먼저 수신자를 선택해주세요.")
                return
            # 모달은 TextInput만 허용 -> 내용 입력만 모달로 처리
            await interaction.response.send_modal(LetterContentModal(target_user_id=self.selected_user_id))
        except Exception as e:
            print(f"[RecipientSelectView.open_letter_modal] Error: {e}")
            await safe_respond(interaction, content="😥 모달을 띄우는 중 오류가 발생했어요.")

class LetterContentModal(discord.ui.Modal, title="익명 편지 작성"):
    """편지 내용을 입력하는 모달 (TextInput만)."""
    def __init__(self, target_user_id: int):
        super().__init__()
        self.target_user_id = target_user_id

    content = discord.ui.TextInput(
        label="편지 내용",
        style=discord.TextStyle.paragraph,
        placeholder="따뜻한 마음을 담아 편지를 작성해보세요...",
        required=True,
        max_length=1500
    )

    async def on_submit(self, interaction: discord.Interaction):
        try:
            target_user = await interaction.client.fetch_user(self.target_user_id)

            embed = discord.Embed(
                title="💌 익명의 편지가 도착했어요!",
                description=self.content.value,
                color=discord.Color.blurple()
            )
            embed.set_footer(text="아래 '답장하기' 버튼을 눌러 딱 한 번 답장할 수 있어요.")

            view = ReplyButtonView(original_sender_id=interaction.user.id)

            try:
                await target_user.send(embed=embed, view=view)
            except discord.errors.Forbidden:
                await safe_respond(interaction, content=f"😥 {target_user.mention}님에게 편지를 보낼 수 없습니다. 상대방이 DM을 허용했는지 확인해주세요.")
                return

            await safe_respond(interaction, content=f"✅ {target_user.mention}님에게 편지를 성공적으로 보냈습니다!")
        except Exception as e:
            print(f"[LetterContentModal.on_submit] Error: {e}")
            await safe_respond(interaction, content=f"😥 오류가 발생했습니다: {e}")

class ReplyButtonView(discord.ui.View):
    """DM에 첨부되는 '답장하기' 버튼 뷰."""
    def __init__(self, original_sender_id: int):
        super().__init__(timeout=None)
        self.original_sender_id = original_sender_id

    @discord.ui.button(
        label="답장하기 📬",
        style=discord.ButtonStyle.secondary,
        custom_id="persistent_view:reply_button"  # 고정 custom_id
    )
    async def reply_button_callback(self, interaction: discord.Interaction, button: discord.ui.Button):
        try:
            # 모달로 답장 내용 입력
            await interaction.response.send_modal(ReplyModal(original_sender_id=self.original_sender_id))
        except Exception as e:
            print(f"[reply_button_callback] Error: {e}")
            await safe_respond(interaction, content="😥 모달을 띄우는 중 오류가 발생했어요.")

class ReplyModal(discord.ui.Modal, title="답장 작성"):
    """답장 내용을 입력하는 모달 (TextInput만)."""
    def __init__(self, original_sender_id: int):
        super().__init__()
        self.original_sender_id = original_sender_id

    content = discord.ui.TextInput(
        label="답장 내용",
        style=discord.TextStyle.paragraph,
        placeholder="한 번만 보낼 수 있으니, 신중하게 작성해주세요.",
        required=True,
        max_length=1000
    )

    async def on_submit(self, interaction: discord.Interaction):
        try:
            original_sender = await interaction.client.fetch_user(self.original_sender_id)

            embed = discord.Embed(
                title="📬 답장이 도착했어요!",
                description=self.content.value,
                color=discord.Color.green()
            )
            embed.set_footer(text=f"From: {interaction.user.display_name} (익명)")

            try:
                await original_sender.send(embed=embed)
            except discord.errors.Forbidden:
                await safe_respond(interaction, content="😥 답장을 보내는 데 실패했습니다. 상대방이 DM을 허용했는지 확인해주세요.")
                return

            await safe_respond(interaction, content="✅ 답장을 성공적으로 보냈습니다!")
        except Exception as e:
            print(f"[ReplyModal.on_submit] Error: {e}")
            await safe_respond(interaction, content=f"😥 오류가 발생했습니다: {e}")

# ----------------------------
# 클라이언트 / 커맨드
# ----------------------------
class MyClient(discord.Client):
    def __init__(self, *, intents: discord.Intents):
        super().__init__(intents=intents)
        self.persistent_views_added = False

    async def on_ready(self):
        try:
            if not self.persistent_views_added:
                # 영구 뷰 등록 (버튼 custom_id 고정으로 복원 가능)
                self.add_view(LetterButtonView())
                self.persistent_views_added = True

            print(f'✅ {self.user} (ID: {self.user.id}) 가 성공적으로 로그인했습니다.')

            # 서버 커맨드 동기화
            if SERVER_ID:
                await tree.sync(guild=discord.Object(id=SERVER_ID))
                print(f"🔁 Slash commands synced to guild: {SERVER_ID}")
            else:
                print("⚠ SERVER_ID가 설정되지 않아 커맨드 동기화를 건너뜁니다.")
        except Exception as e:
            print(f"[on_ready] Error during sync: {e}")

intents = discord.Intents.default()
intents.members = True  # UserSelect를 안정적으로 쓰려면 권장 (개발자 포털에서 ON 필요)

client = MyClient(intents=intents)
tree = app_commands.CommandTree(client)

@tree.command(
    name="편지함설치",
    description="지정한 채널에 익명 편지 쓰기 버튼을 설치하고 고정합니다.",
    guild=discord.Object(id=SERVER_ID) if SERVER_ID else None
)
@app_commands.describe(channel="편지함을 설치할 텍스트 채널을 선택하세요.")
@app_commands.checks.has_permissions(administrator=True)
async def setup_letter_box(interaction: discord.Interaction, channel: discord.TextChannel):
    try:
        await interaction.response.defer(ephemeral=True)
        embed = discord.Embed(
            title="💌 익명 편지함",
            description="아래 버튼을 눌러 서버의 다른 멤버에게 익명으로 편지를 보낼 수 있습니다.\n편지와 답장은 모두 봇과의 DM을 통해 비밀리에 전달됩니다.",
            color=discord.Color.gold()
        )
        sent_message = await channel.send(embed=embed, view=LetterButtonView())
        try:
            await sent_message.pin()
            await interaction.followup.send(content=f"✅ {channel.mention} 채널에 편지함을 성공적으로 설치하고 고정했습니다.", ephemeral=True)
        except discord.errors.Forbidden:
            await interaction.followup.send(content=f"✅ {channel.mention} 채널에 편지함을 설치했습니다. (핀 고정 권한이 없어 고정은 건너뜁니다.)", ephemeral=True)
    except discord.errors.Forbidden:
        await safe_respond(interaction, content=f"😥 {channel.mention} 채널에 메시지를 보내거나 고정할 권한이 없습니다. 봇의 '메시지 관리' 권한을 확인해주세요.")
    except Exception as e:
        print(f"[setup_letter_box] Error: {e}")
        await safe_respond(interaction, content=f"😥 오류가 발생했습니다: {e}")

@tree.error
async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    print(f"[app_commands error] {error}")
    await safe_respond(interaction, content="😥 명령 실행 중 오류가 발생했습니다.")

# ----------------------------
# 실행
# ----------------------------
if __name__ == "__main__":
    if not BOT_TOKEN or not SERVER_ID:
        print("🚨 오류: .env 파일에 BOT_TOKEN과 SERVER_ID를 설정해주세요. (SERVER_ID는 정수)")
    else:
