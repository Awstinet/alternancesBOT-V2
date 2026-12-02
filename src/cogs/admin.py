import discord
from discord import app_commands
from discord.ext import commands

from config import config, EDITABLE_KEYS, setConfigValue
from datas.databaseHandler import setSetting, addFilter, deleteFilter, getAllFilters

COLOR_INFO = 0x5865F2
COLOR_SUCCESS = 0x57F287
COLOR_ERROR = 0xED4245

KEY_HELP = {
    "LOCATION": "Ville de recherche (HelloWork uniquement ; LinkedIn et France Travail : national)",
    "SCRAPING_INTERVAL_MINUTES": "Minutes entre 2 scrapings des sites",
    "SCRAPING_MAX_RESULTS": "Nombre max d'offres par mot-clef et par site",
    "TOGGLE_SCRAPING": "Active / désactive le scraping (true / false)",
    "ENABLED_WEBSITES": "Sites actifs, séparés par des virgules (linkedin, hellowork, francetravail)",
    "DAYS_BEFORE_REVIVAL": "Jours entre une candidature et sa relance",
    "CUSTOM_SCRAPING_INTERVAL_HOURS": "Heures entre 2 vérifications des pages entreprises",
}

admin_only = app_commands.default_permissions(administrator=True)
admin_check = app_commands.checks.has_permissions(administrator=True)


def _fmt(value) -> str:
    return ", ".join(value) if isinstance(value, list) else str(value)


class AdminCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_app_command_error(self, interaction: discord.Interaction, error: app_commands.AppCommandError):
        message = "Commande réservée aux administrateurs." if isinstance(error, app_commands.MissingPermissions) else f"Erreur : `{error}`"
        if interaction.response.is_done():
            await interaction.followup.send(message, ephemeral=True)
        else:
            await interaction.response.send_message(message, ephemeral=True)

    @app_commands.command(name="admin-config", description="[Admin] Voir les réglages du bot")
    @admin_only
    @admin_check
    async def admin_config(self, interaction: discord.Interaction):
        embed = discord.Embed(title="Réglages du bot", color=COLOR_INFO)
        for key in EDITABLE_KEYS:
            embed.add_field(name=f"{key} = {_fmt(getattr(config, key))}", value=KEY_HELP[key], inline=False)
        embed.set_footer(text="Modifie un réglage avec /admin-set")
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="admin-set", description="[Admin] Modifier un réglage du bot")
    @app_commands.describe(cle="Réglage à modifier", valeur="Nouvelle valeur")
    @app_commands.choices(cle=[app_commands.Choice(name=k, value=k) for k in EDITABLE_KEYS])
    @admin_only
    @admin_check
    async def admin_set(self, interaction: discord.Interaction, cle: app_commands.Choice[str], valeur: str):
        try:
            value = setConfigValue(cle.value, valeur)
        except ValueError as e:
            await interaction.response.send_message(f"Valeur invalide : {e}", ephemeral=True)
            return
        setSetting(cle.value, _fmt(value))
        await interaction.response.send_message(
            embed=discord.Embed(
                title="Réglage mis à jour",
                description=f"**{cle.value}** = `{_fmt(value)}`\n(pris en compte au prochain cycle)",
                color=COLOR_SUCCESS,
            ),
            ephemeral=True,
        )

    @app_commands.command(name="admin-filtre-ajouter", description="[Admin] Créer un filtre (mot-clef) en base")
    @app_commands.describe(nom="Mot-clef de recherche, ex : alternance développeur")
    @admin_only
    @admin_check
    async def admin_filtre_ajouter(self, interaction: discord.Interaction, nom: app_commands.Range[str, 1, 100]):
        nom = nom.strip()
        created = addFilter(nom)
        await interaction.response.send_message(
            f"Filtre **{nom}** créé." if created else f"Le filtre **{nom}** existe déjà.",
            ephemeral=True,
        )

    @app_commands.command(name="admin-filtre-supprimer", description="[Admin] Supprimer un filtre (et ses abonnements)")
    @app_commands.describe(nom="Nom exact du filtre")
    @admin_only
    @admin_check
    async def admin_filtre_supprimer(self, interaction: discord.Interaction, nom: str):
        deleted = deleteFilter(nom.strip())
        await interaction.response.send_message(
            f"Filtre **{nom}** supprimé." if deleted else f"Aucun filtre nommé **{nom}**.",
            ephemeral=True,
        )

    @admin_filtre_supprimer.autocomplete("nom")
    async def _filtre_autocomplete(self, interaction: discord.Interaction, current: str):
        return [
            app_commands.Choice(name=n, value=n)
            for n in getAllFilters().values()
            if current.lower() in n.lower()
        ][:25]


async def setup(bot: commands.Bot):
    await bot.add_cog(AdminCog(bot))
