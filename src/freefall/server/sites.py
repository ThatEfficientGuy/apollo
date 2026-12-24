"""The well-known websites, by voice: their menus and pages ("my orders",
"the images", "sort by popular", "the talk page", "this article in French",
"next page").

Nearly every entry of a site's menu is a page with an address of its own, so
nothing has to be found on the screen and no model is asked: Apollo goes there
in the same tab. What has no address is a button, pressed by its name, read
through Windows. Looked up on the sites themselves on 2026-12-24 (Reddit,
Amazon and the pages behind a sign-in could not be: their addresses are the
published ones).

Nothing here buys, sends, posts or signs in. An address is made from the lists
below, the address the browser shows, and the words of the user. What a page
says never decides where to go."""

from __future__ import annotations

import asyncio
import re
import time
from dataclasses import dataclass, field
from urllib.parse import parse_qs, quote, quote_plus, unquote, urlsplit

from ..instant import InstantError, Intent, is_browser
from . import player

_I = re.I


@dataclass(frozen=True)
class Page:
    called: str  # what people say for it
    where: str  # "/path", a whole address, or "press: name" for a button; {x} from the address in front
    said: str  # "your orders"
    needs: str = ""  # this must be in the address: a repository, a channel, a search


@dataclass(frozen=True)
class Site:
    name: str
    said: str  # how it is called
    host: str  # what its address is
    home: str
    search: str = ""  # its search page, the words come last
    pages: tuple[Page, ...] = ()
    kinds: dict = field(default_factory=dict)  # {x} from the address


def P(called: str, where: str, said: str, needs: str = "") -> Page:
    return Page(called, where, said, needs)


_SEARCHED = r"[?&](?:q|k|term|search_query)="
SITES = {
    "youtube": Site("YouTube", r"you ?tube", r"(?:www\.|m\.)?youtube\.com", "https://www.youtube.com/", "https://www.youtube.com/results?search_query=", (
        P(r"videos?|all (?:the |his |her |their )?videos|uploads|vid[ée]os", "{channel}/videos", "the videos of this channel", "channel"),
        P(r"shorts", "{channel}/shorts", "the Shorts of this channel", "channel"),
        P(r"live(?: ?streams?| videos)?|streams?|directs?", "{channel}/streams", "the live streams of this channel", "channel"),
        P(r"playlists?", "{channel}/playlists", "the playlists of this channel", "channel"),
        P(r"posts?|community|communaut[ée]", "{channel}/posts", "the posts of this channel", "channel"),
        P(r"(?:channel )?home", "{channel}/featured", "the front of this channel", "channel"),
        P(r"(?:sorted? by |by )?(?:popular(?:ity)?|most (?:popular|viewed|watched)(?: videos| ones)?|populaires?|(?:les )?plus (?:populaires?|vues?))", "press: popular|populaires", "the most popular ones", "channel"),
        P(r"(?:sorted? by |by )?(?:oldest|les plus anciennes)(?: videos| ones| first)?", "press: oldest|les plus anciennes|date d'ajout \\(la plus ancienne\\)", "the oldest ones", "channel"),
        P(r"(?:sorted? by |by )?(?:latest|newest|most recent|recent|new|les plus r[ée]centes|r[ée]centes)(?: videos| ones| first)?", "press: latest|r[ée]centes|les plus r[ée]centes", "the latest ones", "channel"),
        # What the search can be narrowed to, as its own menu does.
        P(r"(?:only )?(?:the )?videos?(?: only)?", "{results}&sp=EgIQAQ%253D%253D", "only videos", "results"),
        P(r"(?:only )?(?:the )?(?:channels?|cha[iî]nes)(?: only)?", "{results}&sp=EgIQAg%253D%253D", "only channels", "results"),
        P(r"(?:only )?(?:the )?playlists?(?: only)?", "{results}&sp=EgIQAw%253D%253D", "only playlists", "results"),
        P(r"(?:only )?(?:the )?shorts(?: only)?", "{results}&sp=EgIQCQ%253D%253D", "only Shorts", "results"),
        P(r"(?:only )?(?:the )?(?:movies|films)(?: only)?", "{results}&sp=EgIQBA%253D%253D", "only films", "results"),
        P(r"(?:only )?(?:the )?live(?: (?:ones|videos|streams?))?(?: only)?|en direct", "{results}&sp=EgJAAQ%253D%253D", "what is live", "results"),
        P(r"(?:only )?(?:the )?short (?:ones|videos)|(?:videos? )?under (?:three|3|four|4|five|5) minutes", "{results}&sp=EgIYBA%253D%253D", "videos under 3 minutes", "results"),
        P(r"(?:only )?(?:the )?long(?:er)? (?:ones|videos)|(?:videos? )?(?:over|longer than|more than) (?:twenty|20) minutes|les longues(?: vid[ée]os)?", "{results}&sp=EgIYAg%253D%253D", "videos over 20 minutes", "results"),
        P(r"(?:the |only )?(?:ones |videos )?(?:from |of |uploaded |posted )?(?:today|aujourd'hui|d'aujourd'hui)", "{results}&sp=EgIIAg%253D%253D", "videos of today", "results"),
        P(r"(?:the |only )?(?:ones |videos )?(?:from |of |uploaded |posted )?(?:this week|the last week|cette semaine|recent(?: ones| videos)?|(?:the )?(?:newest|latest|most recent)(?: ones| videos)?)", "{results}&sp=EgIIAw%253D%253D", "videos of this week", "results"),
        P(r"(?:the |only )?(?:ones |videos )?(?:from |of |uploaded |posted )?(?:this month|the last month|ce mois(?:-ci)?)", "{results}&sp=EgIIBA%253D%253D", "videos of this month", "results"),
        P(r"(?:the |only )?(?:ones |videos )?(?:from |of |uploaded |posted )?(?:this year|the last year|cette ann[ée]e)", "{results}&sp=EgIIBQ%253D%253D", "videos of this year", "results"),
        P(r"(?:sort(?:ed)? by |by )?(?:popular(?:ity)?|views?|view count|most (?:popular|viewed|watched)(?: videos| ones)?|populaires?|(?:les )?plus (?:populaires?|vues?))", "{results}&sp=CAM%253D", "the most watched ones", "results"),
        P(r"(?:search )?filters?|filtres?", "press: search filters|filtres de recherche|filters|filtres", "the filters", "results"),
        P(r"(?:side ?bar|side menu|main menu|menu|guide|left menu)", "press: guide", "the menu"),
        P(r"notifications?|bell", "press: notifications.*", "your notifications"),
        P(r"downloads?|t[ée]l[ée]chargements?", "/feed/downloads", "your downloads on YouTube"),
        P(r"gaming|jeux vid[ée]o", "/gaming", "Gaming"),
        P(r"(?:you ?tube |my |account )settings|param[èe]tres(?: (?:du compte|de you ?tube))|account", "/account", "your YouTube settings"),
        P(r"(?:you ?tube )?studio|creator studio", "https://studio.youtube.com/", "YouTube Studio"),
    ), {"channel": r"youtube\.com/(?P<channel>@[^/?#]+|(?:channel|c|user)/[^/?#]+)", "results": r"youtube\.com(?P<results>/results\?(?:[^#]*&)?search_query=[^&#]+)"}),
    "google": Site("Google", r"google", r"(?:www\.)?google\.[a-z.]{2,6}", "https://www.google.com/", "https://www.google.com/search?q=", (
        P(r"images?|pictures?|photos?", "/search?q={q}&udm=2", "the images", "q"),
        P(r"videos?|vid[ée]os?", "/search?q={q}&udm=7", "the videos", "q"),
        P(r"news|actualit[ée]s|actus?", "/search?q={q}&tbm=nws", "the news", "q"),
        P(r"shopping|products?|shops?|achats?", "/search?q={q}&udm=28", "Shopping", "q"),
        P(r"books?|livres?", "/search?q={q}&udm=36", "the books", "q"),
        P(r"forums?|discussions?", "/search?q={q}&udm=18", "the forums", "q"),
        P(r"short videos?|shorts|vid[ée]os courtes", "/search?q={q}&udm=39", "the short videos", "q"),
        P(r"maps?|plans?|cartes?", "/maps/search/{q}", "the map", "q"),
        P(r"ai mode|ai|mode ia", "/search?q={q}&udm=50", "AI Mode", "q"),
        P(r"web(?: results?)?|links only|only links", "/search?q={q}&udm=14", "only web pages", "q"),
        P(r"all(?: results?)?|everything|normal results|tous?(?: les r[ée]sultats)?", "/search?q={q}", "all results", "q"),
        P(r"(?:results? )?(?:from |of |in )?(?:the )?(?:last|past) hour|(?:de )?la derni[èe]re heure", "/search?q={q}&tbs=qdr:h", "results of the last hour", "q"),
        P(r"(?:results? )?(?:from |of |in )?(?:today|the (?:last|past) (?:day|24 hours))|(?:d')?aujourd'hui", "/search?q={q}&tbs=qdr:d", "results of the last day", "q"),
        P(r"(?:results? )?(?:from |of |in )?(?:this week|the (?:last|past) week|cette semaine)|(?:the )?(?:most )?(?:recent|new|latest)(?: results| ones)?", "/search?q={q}&tbs=qdr:w", "results of the last week", "q"),
        P(r"(?:results? )?(?:from |of |in )?(?:this month|the (?:last|past) month|ce mois(?:-ci)?)", "/search?q={q}&tbs=qdr:m", "results of the last month", "q"),
        P(r"(?:results? )?(?:from |of |in )?(?:this year|the (?:last|past) year|cette ann[ée]e)", "/search?q={q}&tbs=qdr:y", "results of the last year", "q"),
        P(r"tools|(?:search )?filters?|outils", "press: tools|outils", "the tools", "q"),
        P(r"more|(?:the )?more menu|plus", "press: more filters|more|plus", "the rest of the menu", "q"),
        P(r"(?:google |all (?:the )?|other )?apps|applications(?: google)?", "press: google apps|applications google", "Google's apps"),
    ), {"q": r"google\.[a-z.]{2,6}/search\?(?:[^#]*&)?q=(?P<q>[^&#]+)"}),
    "maps": Site("Google Maps", r"(?:google )?maps", r"(?:www\.)?google\.[a-z.]{2,6}/maps", "https://www.google.com/maps", "https://www.google.com/maps/search/?api=1&query=", (
        P(r"satellite(?: view| map| images?)?|vue satellite", "/maps/@?api=1&map_action=map&basemap=satellite{at}", "the satellite pictures"),
        P(r"terrain|relief", "/maps/@?api=1&map_action=map&basemap=terrain{at}", "the terrain"),
        P(r"(?:normal|default|road|street|simple) (?:map|view)|road ?map|plan", "/maps/@?api=1&map_action=map&basemap=roadmap{at}", "the plain map"),
        P(r"traffic|traffic jams|trafic|circulation|bouchons", "/maps/@?api=1&map_action=map&layer=traffic{at}", "the traffic"),
        P(r"(?:public )?(?:transit|transport)|metro|subway|bus(?:es)?|transports(?: en commun)?", "/maps/@?api=1&map_action=map&layer=transit{at}", "public transport"),
        P(r"(?:bike|bicycle|cycling)(?: paths?| lanes?| routes?)|v[ée]los?|pistes cyclables", "/maps/@?api=1&map_action=map&layer=bicycling{at}", "the bicycle paths"),
        P(r"(?:my )?location|where i am|ma position|o[ùu] je suis", "press: (?:show )?your location.*|votre position.*", "where you are"),
        P(r"directions|route|itin[ée]raire", "press: directions.*|itin[ée]raires?.*", "the directions"),
    ), {"at": r"/@(?P<at>-?[\d.]+,-?[\d.]+(?:,[\d.]+z)?)"}),
    "wikipedia": Site("Wikipedia", r"wikip[ée]dia|wiki", r"(?:[a-z-]{2,12}\.)?(?:m\.)?wikipedia\.org", "https://en.wikipedia.org/wiki/Main_Page", "https://en.wikipedia.org/w/index.php?search=", (
        P(r"(?:a |an |any |some )?random (?:page|article|one)|(?:page|article) (?:au hasard|al[ée]atoire)", "/wiki/Special:Random", "a random article"),
        P(r"(?:the )?(?:main|home|front|first) ?page|home|accueil", "/", "the main page"),
        P(r"talk(?: page)?|discussions?(?: page)?", "/wiki/Talk:{title}", "the talk page", "title"),
        P(r"(?:page |edit |view |article )?history|(?:past )?(?:revisions|versions|changes)|historique|anciennes versions", "/w/index.php?title={title}&action=history", "the past versions of this article", "title"),
        P(r"(?:page |wiki )?source|wiki ?text|code source", "/w/index.php?title={title}&action=raw&ctype=text/plain", "the source of this article", "title"),
        P(r"article|read(?: page| tab)?|content page", "/wiki/{title}", "the article", "title"),
        P(r"(?:what|pages (?:that|which)) links? (?:here|to (?:this|it)(?: page| article)?)|pages li[ée]es", "/wiki/Special:WhatLinksHere/{title}", "the pages that link here", "title"),
        P(r"(?:page |article )?info(?:rmation)?(?: page)?", "/w/index.php?title={title}&action=info", "what is known about this page", "title"),
        P(r"(?:printable|print) version|version imprimable", "/w/index.php?title={title}&printable=yes", "the version for printing", "title"),
        P(r"(?:table of )?contents?|toc|sommaire|table des mati[èe]res", "press: (?:toggle the table of )?contents|(?:toggle the table of|basculer la table des) (?:contents|mati[èe]res)|sommaire", "the contents", "title"),
        P(r"current events|(?:the )?news|actualit[ée]s", "/wiki/Portal:Current_events", "what happens now"),
        P(r"(?:other |all (?:the )?)?languages?(?: list| menu)?|(?:autres )?langues", "press: \\d+ (?:languages?|langues)|(?:go to|aller).*language.*|\\d+ langues", "the languages", "title"),
        P(r"tools(?: menu)?|outils", "press: tools|outils", "the tools", "title"),
        P(r"(?:page )?appearance|(?:text )?size(?: menu)?|dark mode|apparence", "press: appearance|apparence", "the look of the page"),
        P(r"(?:main |side )?menu|side ?bar", "press: main menu|menu principal", "the menu"),
    ), {"title": r"wikipedia\.org/wiki/(?:Talk:|Discussion:)?(?P<title>(?!Special:|Sp%C3%A9cial:|Main_Page)[^?#]+)", "title2": r"wikipedia\.org/w/index\.php\?(?:[^#]*&)?title=(?:Talk:|Discussion:)?(?P<title2>[^&#]+)"}),
    "github": Site("GitHub", r"git ?hub", r"github\.com", "https://github.com/", "https://github.com/search?type=repositories&q=", (
        P(r"code|files|main page of (?:the |this )?repo(?:sitory)?", "/{repo}", "the code", "repo"),
        P(r"(?:open )?issues?|bugs?", "/{repo}/issues", "the issues", "repo"),
        P(r"closed issues?", "/{repo}/issues?q=is%3Aissue+state%3Aclosed", "the closed issues", "repo"),
        P(r"pull ?requests?|prs?|pulls?|merge requests?", "/{repo}/pulls", "the pull requests", "repo"),
        P(r"actions?|workflows?|ci", "/{repo}/actions", "the actions", "repo"),
        P(r"projects?", "/{repo}/projects", "the projects", "repo"),
        P(r"discussions?", "/{repo}/discussions", "the discussions", "repo"),
        P(r"wiki", "/{repo}/wiki", "the wiki", "repo"),
        P(r"security", "/{repo}/security", "the security page", "repo"),
        P(r"insights?|stat(?:istic)?s", "/{repo}/pulse", "the insights", "repo"),
        P(r"(?:latest |last |newest )release|derni[èe]re version", "/{repo}/releases/latest", "the latest release", "repo"),
        P(r"(?:latest |all (?:the )?)?releases?|versions?|downloads?", "/{repo}/releases", "the releases", "repo"),
        P(r"tags?", "/{repo}/tags", "the tags", "repo"),
        P(r"branch(?:es)?|branches", "/{repo}/branches", "the branches", "repo"),
        P(r"(?:latest |last )?(?:commits?|changes)|history", "/{repo}/commits", "the commits", "repo"),
        P(r"contributors?", "/{repo}/graphs/contributors", "the contributors", "repo"),
        P(r"forks?", "/{repo}/forks", "the forks", "repo"),
        P(r"stargazers|who starred (?:it|this)", "/{repo}/stargazers", "who starred it", "repo"),
        P(r"read ?me(?: file)?", "/{repo}#readme", "the readme", "repo"),
        P(r"(?:repo(?:sitory)? )settings", "/{repo}/settings", "the settings of this repository", "repo"),
        P(r"trending(?: repos(?:itories)?| page)?|tendances", "/trending", "what is trending"),
        P(r"notifications?|inbox", "/notifications", "your notifications"),
        P(r"(?:my )?stars|starred(?: repos(?:itories)?)?|(?:my )?favou?rites", "/stars", "your stars"),
        P(r"explore", "/explore", "Explore"),
        P(r"my issues", "/issues", "your issues"),
        P(r"my pull ?requests|my prs", "/pulls", "your pull requests"),
        P(r"(?:account |my |git ?hub )?settings|param[èe]tres", "/settings/profile", "your GitHub settings"),
        P(r"gists?|my gists", "https://gist.github.com/", "your gists"),
        P(r"(?:new|create a(?: new)?) repo(?:sitory)?", "/new", "the page for a new repository"),
    ), {"repo": r"github\.com/(?P<repo>(?!(?:orgs|search|settings|topics|trending|notifications|explore|marketplace|features|login|sponsors|collections|stars|issues|pulls|new|about|pricing|users)(?:/|$|\?))[\w.-]+/[\w.-]+)"}),
    "reddit": Site("Reddit", r"reddit", r"(?:www\.|old\.|new\.|sh\.)?reddit\.com", "https://www.reddit.com/", "https://www.reddit.com/search/?q=", (
        P(r"(?:sorted? by |by )?hot(?: posts)?", "{sub}/hot/", "the hot posts"),
        P(r"(?:sorted? by |by )?(?:new|newest|latest|recent)(?: posts)?|nouveaux(?: posts)?", "{sub}/new/", "the newest posts"),
        P(r"(?:sorted? by |by )?rising(?: posts)?", "{sub}/rising/", "the rising posts"),
        P(r"(?:the )?(?:sorted? by |by )?(?:top|best)(?: posts)?(?: (?:of|from) (?:all time|ever)| ever| of all time)", "{sub}/top/?t=all", "the best posts ever"),
        P(r"(?:sorted? by |by )?top(?: posts)?(?: (?:of |from )?(?:the |this )?(?:last |past )?month)", "{sub}/top/?t=month", "the best posts of the month"),
        P(r"(?:sorted? by |by )?top(?: posts)?(?: (?:of |from )?(?:the |this )?(?:last |past )?year)", "{sub}/top/?t=year", "the best posts of the year"),
        P(r"(?:sorted? by |by )?top(?: posts)?(?: (?:of |from )?(?:the |this )?(?:last |past )?week)", "{sub}/top/?t=week", "the best posts of the week"),
        P(r"(?:sorted? by |by )?(?:top|best)(?: posts)?(?: (?:of |from )?today)?|meilleurs(?: posts)?", "{sub}/top/", "the best posts of today"),
        P(r"popular|populaire", "/r/popular/", "what is popular"),
        P(r"all|r ?/ ?all", "/r/all/", "all of Reddit"),
        P(r"(?:my )?(?:messages|chats?|inbox)", "/message/inbox/", "your messages"),
        P(r"notifications?", "/notifications", "your notifications"),
        P(r"(?:my )?saved(?: posts)?|(?:posts )?i saved|enregistr[ée]s", "/user/me/saved/", "what you saved"),
        P(r"(?:my )?profile|my posts|mon profil", "/user/me/", "your profile"),
        P(r"(?:account |my |reddit )?settings|param[èe]tres", "/settings", "your Reddit settings"),
    ), {"sub": r"reddit\.com(?P<sub>/r/\w+)"}),
    "amazon": Site("Amazon", r"amazon", r"(?:www\.)?amazon\.[a-z.]{2,6}", "https://www.amazon.com/", "https://www.amazon.com/s?k=", (
        P(r"(?:my )?(?:orders?(?: history)?|purchases)|(?:mes )?commandes|what i (?:ordered|bought)", "/gp/css/order-history", "your orders"),
        P(r"(?:my )?(?:shopping )?(?:cart|basket)|(?:mon )?panier", "/gp/cart/view.html", "your cart"),
        P(r"(?:today's )?(?:deals?|offers?|promotions?)(?: of the day)?|ventes flash|promos?|offres(?: du jour)?", "/deals", "today's deals"),
        P(r"(?:my )?(?:wish ?-?lists?|lists?)|(?:ma |mes )?listes?(?: d'envies)?", "/hz/wishlist/ls", "your lists"),
        P(r"(?:my )?account|(?:mon )?compte", "/gp/css/homepage.html", "your account"),
        P(r"best ?-?sellers?|meilleures ventes", "/gp/bestsellers/", "the best sellers"),
        P(r"(?:customer )?(?:service|support|help)|service client", "/gp/help/customer/display.html", "customer service"),
        P(r"(?:buy(?: it)? again|(?:things )?to buy again)", "/gp/buyagain", "what you bought before"),
        P(r"(?:sort(?:ed)? |order(?:ed)? |tri[ée]?[rs]? |par |by )*(?:(?:price )?(?:low(?:est)?(?: price)?(?: (?:to high(?:est)?|first))?)|cheap(?:est|er)?(?: ones?| first)?|price|(?:le |les )?moins chers?|prix(?: croissants?)?|increasing price)", "{results}&s=price-asc-rank", "the cheapest first", "results"),
        P(r"(?:sort(?:ed)? |order(?:ed)? |tri[ée]?[rs]? |par |by )*(?:(?:price )?high(?:est)?(?: price)?(?: (?:to low(?:est)?|first))?|(?:most )?expensive(?: ones?| first)?|(?:les |le )?plus chers?|prix d[ée]croissants?)", "{results}&s=price-desc-rank", "the most expensive first", "results"),
        P(r"(?:sort(?:ed)? |order(?:ed)? |tri[ée]?[rs]? |par |by )*(?:(?:average |customer |best |top )*(?:reviews?|rat(?:ings?|ed)|stars)(?: ones?| first)?|(?:les )?mieux not[ée]s|avis)", "{results}&s=review-rank", "the best rated first", "results"),
        P(r"(?:sort(?:ed)? |order(?:ed)? |tri[ée]?[rs]? |par |by )*(?:newest|new(?: arrivals?)?|latest|most recent|nouveaut[ée]s|plus r[ée]cents?)(?: ones?| first)?", "{results}&s=date-desc-rank", "the newest first", "results"),
        P(r"(?:sort(?:ed)? |order(?:ed)? |tri[ée]?[rs]? |par |by )*(?:best ?-?sell(?:ing|ers?)|popular(?:ity)?|meilleures ventes)(?: ones?| first)?", "{results}&s=exact-aware-popularity-rank", "the best selling first", "results"),
    ), {"results": r"amazon\.[a-z.]{2,6}(?P<results>/s\?(?:[^#]*&)?k=[^&#]+)"}),
    "twitch": Site("Twitch", r"twitch", r"(?:www\.|m\.)?twitch\.tv", "https://www.twitch.tv/", "https://www.twitch.tv/search?term=", (
        P(r"videos?|(?:past |old )?(?:broadcasts?|vods?|streams)|rediffusions", "/{channel}/videos", "the videos of this channel", "channel"),
        P(r"clips?", "/{channel}/clips", "the clips of this channel", "channel"),
        P(r"schedule|planning|calendar", "/{channel}/schedule", "the schedule of this channel", "channel"),
        P(r"about(?: page)?|[àa] propos", "/{channel}/about", "about this channel", "channel"),
        P(r"(?:the |his |her |their )?(?:live ?)?(?:stream|channel|chat)", "/{channel}", "this channel", "channel"),
        P(r"(?:the channels i |channels i |my )?follow(?:ing|ed)?(?: channels)?|(?:who|what) i follow|suivis?|abonnements", "/directory/following", "the channels you follow"),
        P(r"browse|categories|(?:all (?:the )?)?games|parcourir|cat[ée]gories", "/directory", "the categories"),
        P(r"(?:all (?:the )?)?live channels?|(?:who is|what is) live", "/directory/all", "who is live"),
        P(r"(?:my |account )?settings|param[èe]tres", "/settings/profile", "your Twitch settings"),
        P(r"drops|(?:my )?inventory", "/drops/inventory", "your drops"),
    ), {"channel": r"twitch\.tv/(?P<channel>(?!(?:directory|search|settings|videos|drops|downloads|jobs|turbo|store|subscriptions|wallet|p|u)(?:/|$|\?))\w{2,25})"}),
    "gmail": Site("Gmail", r"g ?-?mail", r"mail\.google\.com", "https://mail.google.com/", "https://mail.google.com/mail/#search/", (
        P(r"(?:my )?inbox|(?:bo[iî]te de )?r[ée]ception|received", "{box}#inbox", "your inbox"),
        P(r"starred(?: (?:mails?|emails?|messages))?|favou?rites|messages suivis|suivis", "{box}#starred", "the starred ones"),
        P(r"sent(?: (?:mails?|emails?|messages|box))?|(?:messages )?envoy[ée]s", "{box}#sent", "what you sent"),
        P(r"drafts?|brouillons?", "{box}#drafts", "your drafts"),
        P(r"spam|junk|ind[ée]sirables", "{box}#spam", "the spam"),
        P(r"trash|bin|deleted(?: (?:mails?|emails?|messages))?|corbeille", "{box}#trash", "the bin"),
        P(r"snoozed|en attente", "{box}#snoozed", "the snoozed ones"),
        P(r"scheduled|programm[ée]s", "{box}#scheduled", "the scheduled ones"),
        P(r"important", "{box}#imp", "the important ones"),
        P(r"all (?:my )?(?:mails?|emails?|messages)|archives?|tous les messages", "{box}#all", "all your mail"),
        P(r"promotions?", "{box}#category/promotions", "the promotions"),
        P(r"social|r[ée]seaux sociaux", "{box}#category/social", "the social ones"),
        P(r"settings|param[èe]tres", "{box}#settings/general", "the settings of Gmail"),
    ), {"box": r"mail\.google\.com(?P<box>/mail/u/\d/)"}),
    "drive": Site("Google Drive", r"(?:google )?drive", r"drive\.google\.com", "https://drive.google.com/drive/my-drive", "https://drive.google.com/drive/search?q=", (
        P(r"my (?:drive|files)|mon drive", "/drive/my-drive", "your files"),
        P(r"recent(?: files)?|r[ée]cents?", "/drive/recent", "the recent files"),
        P(r"shared(?: (?:with me|files))?|partag[ée]s(?: avec moi)?", "/drive/shared-with-me", "what is shared with you"),
        P(r"starred(?: files)?|suivis|favou?rites", "/drive/starred", "the starred files"),
        P(r"trash|bin|corbeille", "/drive/trash", "the bin"),
        P(r"storage|space|stockage", "/drive/quota", "your storage"),
    )),
    "x": Site("X", r"twitter|x\.com", r"(?:www\.|mobile\.)?(?:x|twitter)\.com", "https://x.com/home", "https://x.com/search?q=", (
        P(r"explore|trending|trends|tendances", "/explore/tabs/trending", "what is trending"),
        P(r"notifications?", "/notifications", "your notifications"),
        P(r"(?:my )?(?:messages|dms?|chats?)", "/messages", "your messages"),
        P(r"(?:my )?bookmarks?|signets", "/i/bookmarks", "your bookmarks"),
        P(r"(?:my )?lists?", "/i/lists", "your lists"),
        P(r"communities|communaut[ée]s", "/communities", "your communities"),
        P(r"grok", "/i/grok", "Grok"),
        P(r"settings|param[èe]tres", "/settings", "the settings of X"),
        P(r"(?:latest|newest|recent)(?: (?:posts|tweets|ones))?", "/search?q={q}&f=live", "the newest posts", "q"),
        P(r"people|accounts|users|personnes", "/search?q={q}&f=user", "the people", "q"),
        P(r"(?:photos?|images?|pictures?|media|m[ée]dias?|videos?)", "/search?q={q}&f=media", "the pictures and videos", "q"),
    ), {"q": r"(?:x|twitter)\.com/search\?(?:[^#]*&)?q=(?P<q>[^&#]+)"}),
    "netflix": Site("Netflix", r"netflix", r"(?:www\.)?netflix\.com", "https://www.netflix.com/browse", "https://www.netflix.com/search?q=", (
        P(r"(?:my )?(?:list|watch ?-?list)|ma liste", "/browse/my-list", "your list"),
        P(r"(?:tv )?(?:shows?|series)|s[ée]ries", "/browse/genre/83", "the series"),
        P(r"movies|films?", "/browse/genre/34399", "the films"),
        P(r"(?:new(?: and popular| releases)?|popular|latest)|nouveaut[ée]s(?: les plus regard[ée]es)?", "/latest", "what is new and popular"),
        P(r"games|jeux", "/browse/games", "the games"),
        P(r"languages|(?:browse )?by languages?|langues", "/browse/original-audio", "films by language"),
        P(r"account|compte", "/account", "your account"),
    )),
    "instagram": Site("Instagram", r"instagram|insta", r"(?:www\.)?instagram\.com", "https://www.instagram.com/", "", (
        P(r"reels?", "/reels/", "Reels"), P(r"explore|explorer", "/explore/", "Explore"),
        P(r"(?:my )?(?:messages|dms?|inbox)", "/direct/inbox/", "your messages"),
        P(r"settings|param[èe]tres", "/accounts/edit/", "your settings"),
    )),
    "facebook": Site("Facebook", r"facebook", r"(?:www\.|web\.)?facebook\.com", "https://www.facebook.com/", "https://www.facebook.com/search/top/?q=", (
        P(r"market ?place", "/marketplace/", "Marketplace"), P(r"(?:my )?groups?|groupes?", "/groups/feed/", "your groups"),
        P(r"(?:my )?friends?|amis", "/friends", "your friends"), P(r"watch|videos?|reels?", "/watch/", "the videos"),
        P(r"events?|[ée]v[èée]nements?", "/events/", "the events"), P(r"memories|souvenirs", "/memories/", "your memories"),
        P(r"notifications?", "/notifications", "your notifications"), P(r"(?:my )?messages?|messenger", "/messages/", "your messages"),
        P(r"saved|enregistr[ée]s", "/saved/", "what you saved"), P(r"settings|param[èe]tres", "/settings", "your settings"),
    )),
    "linkedin": Site("LinkedIn", r"linked ?in", r"(?:www\.)?linkedin\.com", "https://www.linkedin.com/feed/", "https://www.linkedin.com/search/results/all/?keywords=", (
        P(r"jobs?|emplois?|offres d'emploi", "/jobs/", "the jobs"), P(r"(?:my )?network|r[ée]seau", "/mynetwork/", "your network"),
        P(r"(?:my )?(?:messages|messaging|inbox)|messagerie", "/messaging/", "your messages"), P(r"notifications?", "/notifications/", "your notifications"),
        P(r"(?:my )?profile|mon profil", "/in/me/", "your profile"), P(r"saved(?: posts| jobs)?", "/my-items/", "what you saved"),
    )),
    "tiktok": Site("TikTok", r"tik ?tok", r"(?:www\.)?tiktok\.com", "https://www.tiktok.com/", "https://www.tiktok.com/search?q=", (
        P(r"for you(?: page)?|pour toi", "/foryou", "For You"), P(r"following|suivis?|abonnements", "/following", "who you follow"),
        P(r"explore|explorer", "/explore", "Explore"), P(r"live(?: streams?)?|en direct", "/live", "who is live"), P(r"messages?", "/messages", "your messages"),
    )),
    "chatgpt": Site("ChatGPT", r"chat ?gpt", r"(?:chatgpt\.com|chat\.openai\.com)", "https://chatgpt.com/", "", (
        P(r"(?:a |the )?new (?:chat|conversation|thread)|nouvelle (?:discussion|conversation)|nouveau chat", "/", "a new chat"),
        P(r"(?:image )?library|(?:my )?images|biblioth[èe]que", "/library", "your library"), P(r"gpts?|gpt store", "/gpts", "the GPTs"), P(r"codex", "/codex", "Codex"),
        P(r"settings|param[èe]tres", "/#settings", "the settings of ChatGPT"),
    )),
    "stackoverflow": Site("Stack Overflow", r"stack ?overflow", r"stackoverflow\.com", "https://stackoverflow.com/", "https://stackoverflow.com/search?q=", (
        P(r"questions?", "/questions", "the questions"), P(r"tags?", "/tags", "the tags"), P(r"unanswered(?: questions)?", "/unanswered", "the unanswered questions"), P(r"users?", "/users", "the users"),
    )),
    "huggingface": Site("Hugging Face", r"hugging ?face", r"huggingface\.co", "https://huggingface.co/", "https://huggingface.co/models?search=", (
        P(r"(?:files|versions?)(?: and versions?)?|downloads?|fichiers", "/{model}/tree/main", "the files", "model"),
        P(r"(?:community|discussions?)", "/{model}/discussions", "the discussions", "model"), P(r"(?:model )?card|read ?me", "/{model}", "the model card", "model"),
        P(r"(?:trending |popular )?models?|mod[èe]les?", "/models", "the models"), P(r"(?:latest|newest|new|recent) models?", "/models?sort=created", "the newest models"),
        P(r"data ?sets?", "/datasets", "the datasets"), P(r"spaces?", "/spaces", "the Spaces"), P(r"(?:daily )?papers?", "/papers", "the papers"), P(r"docs|documentation", "/docs", "the documentation"),
    ), {"model": r"huggingface\.co/(?P<model>(?!(?:docs|models|datasets|spaces|papers|settings|blog|tasks|pricing|join|login|organizations|collections)(?:/|$|\?))[\w.-]+/[\w.-]+)"}),
    "ebay": Site("eBay", r"e ?-?bay", r"(?:www\.)?ebay\.[a-z.]{2,6}", "https://www.ebay.com/", "https://www.ebay.com/sch/i.html?_nkw=", (
        P(r"(?:my )?watch ?-?list|(?:things )?i watch", "/mye/myebay/watchlist", "your watchlist"), P(r"(?:my )?(?:purchases|orders)|(?:mes )?achats", "/mye/myebay/purchase", "your purchases"),
        P(r"(?:my )?(?:cart|basket)|panier", "https://cart.ebay.com/", "your cart"), P(r"(?:daily )?deals?|offres?", "/deals", "the deals"),
        P(r"(?:sort(?:ed)? |by )*(?:cheapest|price|lowest price)(?: first| ones)?", "{results}&_sop=15", "the cheapest first", "results"), P(r"(?:sort(?:ed)? |by )*(?:newest|latest|newly listed)(?: first| ones)?", "{results}&_sop=10", "the newest first", "results"),
        P(r"(?:sort(?:ed)? |by )*(?:ending soon(?:est)?|ends first)(?: first)?", "{results}&_sop=1", "what ends first", "results"),
        P(r"(?:only )?auctions?(?: only)?|ench[èe]res", "{results}&LH_Auction=1", "only auctions", "results"), P(r"(?:only )?buy it now(?: only)?", "{results}&LH_BIN=1", "only what has a fixed price", "results"),
    ), {"results": r"ebay\.[a-z.]{2,6}(?P<results>/sch/i\.html\?(?:[^#]*&)?_nkw=[^&#]+)"}),
}  # fmt: skip

_OPENS = r"(?:(?:go (?:back )?(?:in)?to|go (?:back )?(?:on|in)|open(?: up)?|show(?: me)?|see|look at|check(?: out)?|take me(?: back)? to|bring (?:me to|up)|pull up|switch(?: over)? to|get me(?: to)?|give me|click(?: on)?|press(?: on)?|select|choose|put(?: it on)?|filter(?: by| for| on)?|only show(?: me)?|show(?: me)? only|only|sort(?: them| it| this| these| the (?:results|videos|posts))?(?: by| with)?|i want(?: to see)?|let me see|let's see|let's go to|va(?:s)? (?:sur|dans|[àa]|aux?)|ouvre|montre(?:[- ]moi)?|affiche|clique sur|trie(?:r)? par|mets) )"
_THE = r"(?:(?:only|just|the|my|this|that|all the|his|her|their|its|a|an|la|le|les|mes|mon|ma|sa|ses|son|des|aux?) |l'|d')*"
_KIND = r"(?: (?:page|tab|section|menu|part|button|feed|list|view|filter|category|onglet|partie|bouton))?"
_HERE = r"(?: (?:of|for|on|in|from|de|du|sur|dans) (?:the |this |that |my |la |le |cette |ce )?(?:channel|repo(?:sitory)?|project|page|article|site|website|search|video|cha[iî]ne|d[ée]p[ôo]t|projet)| here| ici)?"
_ON = r"(?:\s+(?:on|in|of|from|at|sur|dans|de|chez) (?:my |the )?)"
_LANGUAGES = {
    "english": "en", "anglais": "en", "french": "fr", "français": "fr", "francais": "fr", "spanish": "es", "espagnol": "es", "german": "de", "allemand": "de", "italian": "it", "italien": "it", "portuguese": "pt", "portugais": "pt", "dutch": "nl", "néerlandais": "nl",
    "japanese": "ja", "japonais": "ja", "chinese": "zh", "chinois": "zh", "russian": "ru", "russe": "ru", "arabic": "ar", "arabe": "ar", "korean": "ko", "coréen": "ko", "polish": "pl", "polonais": "pl", "swedish": "sv", "suédois": "sv", "turkish": "tr", "turc": "tr", "greek": "el", "grec": "el", "hindi": "hi", "ukrainian": "uk", "ukrainien": "uk", "simple english": "simple",
}  # fmt: skip
_N = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "un": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5}
# More than one thing asked: not for here.
_TWO = re.compile(r"\b(?:and|then|et|puis)\b", _I)


def site_of(address: str) -> str:
    """Which of them the address is, "" for another one."""
    host = re.sub(r"^\w+://", "", address.strip())
    for key in ("maps", *SITES):
        if re.match(rf"{SITES[key].host}(?=[/?#:]|$)", host, _I):
            return key
    return ""


def _named(said: str) -> tuple[str, str]:
    """("orders", "amazon") of "my orders on Amazon"."""
    for key in ("maps", "drive", *SITES):
        s = SITES[key]
        for how in (rf"(?P<a>.+?){_ON}(?:{s.said})", rf"(?P<v>{_OPENS})(?:the |my )?(?:{s.said})(?:'s)? (?P<a>.+)", rf"(?:{s.said})(?:'s)? (?P<a>.+)"):
            if m := re.fullmatch(how, said, _I):
                return ((m.groupdict().get("v") or "") + m["a"]).strip(), key
    return said, ""


def _page(words: str, key: str) -> list[Page]:
    """The pages of a site that are called so; more than one when it depends on where one is."""
    m = re.fullmatch(rf"{_OPENS}?(?P<a>.+)", words, _I)
    out = []
    for w in dict.fromkeys((words, m["a"] if m else words)):
        out += [p for p in SITES[key].pages if p not in out and re.fullmatch(rf"{_THE}(?:{p.called}){_KIND}{_HERE}", w, _I)]
    return out


def _parts(address: str, key: str) -> dict:
    """What the address in front tells: the repository, the channel, the search."""
    found = {}
    for name, pattern in SITES[key].kinds.items():
        if m := re.search(pattern, address, _I):
            found[name.rstrip("2")] = m[name]
    if key == "youtube" and "channel" in found:
        found["channel"] = "/" + found["channel"]
    return found


def understood(text: str) -> tuple | None:
    """What a sentence asks of a site: ("page", site or "", words), ("search",
    site, words), ("language", code), ("section", words), ("pages", n),
    ("back",), ("home",), ("sub", name), ("way", to, from, how)."""
    said = player._said(re.sub(r"[\"“”«»]", "", text))
    said = re.sub(r"^(?:(?:yeah|yes|no|non|oui|now|then|also|puis|et|and)[\s,]+)+", "", said, flags=_I)
    if not said or len(said) > 120:
        return None
    full = lambda pattern: re.fullmatch(pattern, said, _I)  # noqa: E731
    if m := full(r"(?:(?:show(?: me)?|give me|get|find|open|what are|what's|calculate|donne-moi|montre-moi|trouve) )?(?:the |a |les? |l'|un )?(?:directions?|way|route|itin[ée]raire|chemin|trajet)(?: (?:from|de|depuis) (?P<f>.+?))? (?:to|for|pour|vers|jusqu'[àa]|[àa]) (?P<t>.+?)(?: (?:from|depuis) (?P<f2>.+?))?(?: (?P<h>(?:by|on|with|en|[àa]) (?:car|foot|bike|bicycle|bus|train|metro|public transport|transit|walking|driving|voiture|pied|v[ée]lo|m[ée]tro|transports?(?: en commun)?)|walking|driving))?(?: (?:on|in|with|sur|dans) (?:google )?maps)?"):
        if not re.search(r"(?:this|that|it|the (?:page|file|folder|menu|settings?|top|bottom))$", m["t"], _I) and re.search(r"direction|route|itin|trajet|maps|chemin", said, _I):
            how = "walking" if re.search(r"foot|walk|pied", m["h"] or "", _I) else "bicycling" if re.search(r"bik|bicy|v[ée]lo", m["h"] or "", _I) else "transit" if re.search(r"bus|train|metro|m[ée]tro|trans", m["h"] or "", _I) else "driving" if m["h"] else ""
            return ("way", m["t"], m["f"] or m["f2"] or "", how)
    if m := full(rf"{_OPENS}?(?:the )?(?:sub ?-?reddit|r ?/ ?|are slash |r slash )(?:called |named |of |for |about )?(?P<n>[\w ]{{2,30}}?)(?: on reddit)?|{_OPENS}(?:the )?(?P<n2>[\w ]{{2,30}}?) sub ?-?reddit(?: on reddit)?"):
        return ("sub", re.sub(r"\W", "", m["n"] or m["n2"]))
    if _TWO.search(said):
        return None
    words, named = _named(said)
    if named and _page(words, named):
        return ("page", named, words)
    names = {key: s.said for key, s in SITES.items() if s.search and key not in ("google", "youtube")}
    for key, called in names.items():
        if m := full(rf"(?:search|look|cherche|recherche|regarde)(?: (?:on|in|sur|dans))? (?:the |my )?(?:{called}) (?:for|pour|about|sur) (?P<q>.+)|(?:open|go (?:to|on)|ouvre|va sur) (?:{called}) (?:to )?(?:search|look)(?: for)? (?P<q2>.+)"):
            return ("search", key, m["q"] or m["q2"])
    words, named = said, ""  # "the maps tab" of Google's own menu
    if not named:
        if m := full(rf"(?:(?:show|open|read|see|put|give|translate|switch|change|montre|affiche|ouvre|lis|passe|mets?)(?: me)? )?(?:it|this|the|that|cette?|la|le|l')? ?(?:(?:page|article|one|wiki(?:pedia)?)(?: page| article)? ?)?(?:(?:in|to|into|en) (?:the )?(?P<l>{'|'.join(sorted(_LANGUAGES, key=len, reverse=True))})(?: version)?|(?:the )?(?P<l2>{'|'.join(sorted(_LANGUAGES, key=len, reverse=True))}) (?:version|page|article|one)|version (?P<l3>{'|'.join(_LANGUAGES)}))(?: please)?"):
            return ("language", _LANGUAGES[(m["l"] or m["l2"] or m["l3"]).casefold()])
        if m := full(r"(?:go to |show(?: me)? |open |see )?(?:the )?(?:(?P<n>next|following)|(?P<p>previous|last|prior)) page(?: of (?:the )?results?| of (?:the |this )?(?:search|list))?|(?:go to |va [àa] )?(?:la )?page (?P<fr>suivante|pr[ée]c[ée]dente)(?: des r[ée]sultats)?|(?:see|show(?: me)?|load|voir) (?P<m>more|plus de) (?:results|r[ée]sultats)"):
            back = m["p"] or (m["fr"] or "").casefold().startswith("pr")
            return ("pages", "-1" if back else "+1")
        if m := full(rf"(?:go to |show(?: me)? |open |click(?: on)? |va [àa] (?:la )?)?(?:the )?(?:page (?:number )?(?P<n>\d{{1,2}}|{'|'.join(_N)})|(?P<n2>second|third|fourth|fifth|2nd|3rd|4th|5th) page)(?: of (?:the )?(?:results?|search))?"):
            n = (m["n"] or m["n2"]).casefold()
            n = int(re.sub(r"\D", "", n)) if re.match(r"\d", n) else _N[n]
            return ("pages", str(n)) if 0 < n < 100 else None
        if full(r"(?:go |take me |get )?(?:back )?(?:to )?(?:the |my )?(?:previous|last|other) (?:web ?)?(?:site|website|web ?page)(?: i was on| before)?|(?:go )?back (?:one )?(?:web ?)?(?:site|website)|(?:reviens|retourne|va)(?: (?:sur|au|[àa]))? (?:le |la )?(?:site|page) (?:pr[ée]c[ée]dente?|d'avant)|go back(?: to)? where i was"):
            return ("back",)
        if full(rf"{_OPENS}(?:the |this |la |le )?(?:(?:web ?)?(?:site|website)(?:'s)? )?(?:home ?page|front page|main page|page d'accueil|accueil|home)(?: (?:of|on|de) (?:the |this |ce |cette )?(?:site|website|page))?|go (?:back )?home on (?:this|the) (?:site|website)|(?:the )?home ?page"):
            return ("home",)
        if m := full(r"(?:search|look|find|cherche|recherche)(?: (?:up|for))? (?P<q>.+?) (?:(?:on|in|sur|dans) (?:this|the|ce|cette|le) (?:web ?)?(?:site|website|store|shop|boutique|magasin)|(?:right )?(?:on |in )?here|ici)"):
            if not re.fullmatch(r"(?:it|this|that|something|for|up)", m["q"], _I):
                return ("search", "", m["q"])
        if m := full(rf"{_OPENS}(?:the )?(?:(?:section|part|chapter|heading|partie|chapitre) (?:on |about |called |named |of |sur )?(?:the |la |le )?(?P<s>.+)|(?P<s2>.+?) (?:section|part|chapter|heading|paragraph))(?: of (?:the |this )?(?:page|article))?"):
            return ("section", m["s"] or m["s2"])
    return ("page", "", words) if any(_page(words, key) for key in SITES) else None


async def read(session, text: str) -> Intent | None:
    """This is for a website: the one in front, or one that is named. Which
    one is in front is read from the address, only when the words fit."""
    from . import onscreen

    if not getattr(session, "owner", True) or not session.front_elements():
        return None
    how = understood(text)
    if how is None:
        return None
    act, *more = how
    if act in ("way", "sub") or act in ("page", "search") and more[0]:
        if act == "page" and is_browser(session.front_app()) and any(p.needs for p in _page(more[1], more[0])):
            if site_of(onscreen.address(await onscreen.look(session))) != more[0] and not _free(more[0], more[1]):
                return None  # "the videos on Twitch": of which channel?
        elif act == "page" and not _free(more[0], more[1]):
            return None
        return Intent("site", text=text, keys=how)
    if not is_browser(session.front_app()):
        return None
    if act == "back":
        return Intent("site", text=text, keys=how)
    elements = await onscreen.look(session)
    session.site_seen = (time.monotonic(), elements)  # not read twice for one request
    address = onscreen.address(elements)
    key = site_of(address)
    if act == "page":
        # Only what this site has, and here: "the videos" on a YouTube channel.
        return Intent("site", text=text, keys=how) if key and _fits(key, more[1], address) else None
    if act in ("language", "section"):
        return Intent("site", text=text, keys=how) if key == "wikipedia" and _parts(address, key).get("title") else None
    if act == "search":
        return Intent("site", text=text, keys=how) if key and SITES[key].search else None
    if act == "home":
        return Intent("site", text=text, keys=how) if re.match(r"(?:https?://)?[\w.-]+\.\w{2,}(?:[/?#:]|$)", address) else None
    return Intent("site", text=text, keys=how)


def _free(key: str, words: str) -> Page | None:
    """A page of it that needs nothing from the address."""
    return next((p for p in _page(words, key) if not p.needs and not p.where.startswith("press:") and "{sub}" not in p.where), None)


def _fits(key: str, words: str, address: str) -> Page | None:
    have = _parts(address, key)
    if key == "google" and "q" not in have and re.search(r"/search\?", address):
        have["q"] = ""  # too long an address to hold it: the title does
    return next((p for p in _page(words, key) if not p.needs or p.needs in have), None)


# -------------------------------------------------------------------- doing it


def _whole(address: str) -> str:
    return address if re.match(r"\w+://", address) else "https://" + address


def _root(address: str) -> str:
    parts = urlsplit(_whole(address))
    return f"{parts.scheme}://{parts.netloc}"


def _to(where: str, have: dict, address: str, key: str) -> str:
    """The whole address of a page."""
    if key == "wikipedia" and not re.match(r"(?:https?://)?[a-z-]+\.(?:m\.)?wikipedia", address, _I):
        address = SITES[key].home
    if not address or site_of(address) != key:
        address = SITES[key].home
    have = {"sub": "", "box": "/mail/u/0/", **have}
    have["at"] = f"&center={quote(','.join(have['at'].split(',')[:2]))}" + (f"&zoom={have['at'].split(',')[2].rstrip('z').partition('.')[0]}" if have["at"].count(",") > 1 else "") if have.get("at") else ""
    where = re.sub(r"\{(\w+)\}", lambda m: have.get(m[1], ""), where)
    return where if re.match(r"\w+://", where) else _root(address) + where


async def _arrived(session, was: str, wait: float) -> None:
    """The title of the window changes with the page; reading the whole page
    again and again would take longer than the page does."""
    for _ in range(int(wait / 0.05)):
        if player._title() != was:
            return
        await asyncio.sleep(0.05)


async def go(session, b, target: str, wait: float = 1.5) -> None:
    """Another page in the same tab, through the address bar: an address of
    ours is written, read back, then opened."""
    from . import browser, onscreen

    was = player._title()
    await player._press(b, "control+l")
    await browser._write(b, target)
    await player._press(b, "delete")  # what the browser would add from its history
    there = False
    for _ in range(8):
        if there := onscreen.address(await onscreen.look(session)).strip() == target[:200]:
            break
        await asyncio.sleep(0.06)
    if not there:
        await player._press(b, "escape", "escape")
        raise InstantError("I could not write in the address bar.")
    gate = getattr(b, "gate", None)
    if gate is not None:
        gate.ours = "an address, written and read back by Apollo"
    try:
        await player._press(b, "enter")
    finally:
        if gate is not None:
            gate.ours = ""
    await _arrived(session, was, wait)


async def _press(session, b, elements, pattern: str, said: str) -> str:
    """A button, tab or link of the page by its name."""
    from . import onscreen

    found = [e for e in elements if e.get("role") in ("button", "tab", "link", "menuitem", "combobox", "checkbox", "radio") and re.fullmatch(rf"(?:{pattern})", player._name(e), _I) and all(isinstance(e.get(k), (int, float)) for k in "xywh") and e["w"] >= 4 and e["h"] >= 4]
    if not found:
        raise InstantError(f"I don't see the button for {said} on this page.")
    e = min(found, key=lambda e: (e["y"], e["x"]))
    await player._click(session, b, e)
    return f"Here {'are' if _many(said) else 'is'} {said}."


def _many(said: str) -> bool:
    return bool(re.search(r"^(?:(?:the|your|only|all) )?(?:[\w'-]+ )*?(?:images|videos|news|books|forums|results|pages|posts|issues|requests|actions|projects|discussions|releases|tags|branches|commits|contributors|forks|stars|notifications|orders|deals|lists|sellers|channels|categories|drafts|promotions|files|messages|bookmarks|communities|series|films|games|streams|playlists|settings|downloads|insights|versions|languages|tools|contents|filters|ones|jobs|friends|groups|events|memories|models|datasets|Spaces|papers|questions|users|Shorts|apps|pictures|paths|directions|GPTs|gists|drops|clips|trends|purchases|auctions)\b", said, _I))


def _here(said: str) -> str:
    return f"Here {'are' if _many(said) else 'is'} {said}."


async def run(session, b, intent: Intent) -> str | None:
    """What to say; None when it is not the site's after all."""
    from . import onscreen

    act, *more = intent.keys
    at, elements = getattr(session, "site_seen", None) or (float("-inf"), [])
    session.site_seen = None
    if not is_browser(session.front_app()):
        elements = []
    elif time.monotonic() - at > 1.0:
        elements = await onscreen.look(session)
    address = onscreen.address(elements)
    key = site_of(address)
    if act == "way":
        to, start, how = more
        target = f"https://www.google.com/maps/dir/?api=1&destination={quote_plus(to)}" + (f"&origin={quote_plus(start)}" if start else "") + (f"&travelmode={how}" if how else "")
        return await _open(session, b, key == "maps", target, f"The way to {to}{f' from {start}' if start else ''}.")
    if act == "sub":
        return await _open(session, b, key == "reddit", f"https://www.reddit.com/r/{quote(more[0])}/", f"r/{more[0]}.")
    if act == "back":
        note = await onscreen.go_through_history(session, b, "left")
        if note is None:
            raise InstantError("I don't see the button for that.")
        return note or "Back."
    if act == "page":
        named, words = more
        if named and named != key:
            page = _free(named, words)
            return await _open(session, b, False, _to(page.where, {}, "", named), _here(page.said)) if page else None
        page = _fits(key, words, address) if key else None
        if page is None:
            return None
        if page.where.startswith("press: "):
            return await _press(session, b, elements, page.where[7:], page.said)
        have = _parts(address, key)
        if page.needs == "q" and not have.get("q"):
            have["q"] = quote_plus(_asked(elements))
            if not have["q"]:
                return None
        await go(session, b, _to(page.where, have, address, key))
        return _here(page.said)
    if act == "home":
        target = SITES[key].home if key and key != "wikipedia" else _root(address) + "/"
        await go(session, b, target)
        return "The first page."
    if act == "search":
        if more[0] and more[0] != key:
            search = SITES[more[0]].search
            return await _open(session, b, False, search + (quote(more[1]) if "#" in search else quote_plus(more[1])), f"Here is what {SITES[more[0]].name} has for “{more[1]}”.")
        search = SITES[key].search
        if urlsplit(search).netloc.removeprefix("www.").partition(".")[0] == urlsplit(_whole(address)).netloc.removeprefix("www.").partition(".")[0] or key == "wikipedia":
            search = _root(address) + search[len(_root(search)) :]  # amazon.fr stays amazon.fr
        await go(session, b, search + (quote(more[1]) if "#" in search else quote_plus(more[1])))
        return f"Here is what {SITES[key].name} has for “{more[1]}”."
    if act == "pages":
        return await _turn(session, b, elements, address, key, more[0])
    if act == "language":
        return await _language(session, b, address, more[0])
    return await _section(session, b, address, more[0])


async def _open(session, b, same: bool, target: str, said: str) -> str:
    """In this tab when that site is in front already, else in a new one."""
    from . import onscreen

    if same:
        await go(session, b, target)
    else:
        await b.raw([f'open "{target}"'])
        if onscreen.failed(b):
            raise InstantError("I could not open that page.")
    return said


def _asked(elements) -> str:
    """The words of a Google search, from the title of the page."""
    from . import onscreen

    return re.sub(r"\s+[-–—]\s+(?:Google Search|Recherche Google|Google).*$", "", onscreen.page_title(elements)).strip()


_NEXT = r"(?:go to )?next(?: page)?(?: ?[›»>→])?|(?:aller (?:[àa] la )?)?(?:page )?suivante?|older(?: posts| entries)?|more results|plus de r[ée]sultats|show more(?: results)?|load more|[›»→]"
_BEFORE = r"(?:go to )?(?:previous|prev)(?: page)?|[‹«<←] ?prev(?:ious)?|(?:aller (?:[àa] la )?)?(?:page )?pr[ée]c[ée]dente?|newer(?: posts| entries)?|[‹«←]"
# How a site writes the page in its address, and where it has lists.
_PER = (
    ("google", r"/search", "start"), ("github", r"/search", "p"), ("github", r"/[\w.-]+/[\w.-]+/(?:issues|pulls|releases|tags)", "page"), ("amazon", r"/s", "page"), ("ebay", r"/sch/.*", "_pgn"),
    ("stackoverflow", r"/(?:questions|search|tags|users|unanswered)(?:/tagged/.*)?", "page"), ("huggingface", r"/(?:models|datasets)", "p"),
)  # fmt: skip


async def _turn(session, b, elements, address: str, key: str, how: str) -> str | None:
    """The next page of what is listed, the one before, or page 3."""
    parts = urlsplit(_whole(address))
    asked = parse_qs(parts.query)
    name = next((n for site, where, n in _PER if site == key and re.fullmatch(where, parts.path.rstrip("/"))), "")
    if name and len(address) < 195:
        first = 0 if key == "huggingface" else 1
        now = int((asked.get(name) or ["0"])[0] or 0) // 10 + 1 if key == "google" else int((asked.get(name) or [str(first)])[0] or first) + 1 - first
        want = now + int(how) if how[0] in "+-" else int(how)
        if want < 1:
            return "This is the first page."
        value = (want - 1) * 10 if key == "google" else want - 1 + first
        rest = re.sub(rf"(?:^|&){name}=\d*", "", parts.query).strip("&")
        await go(session, b, f"{parts.scheme}://{parts.netloc}{parts.path}?{rest}{'&' if rest else ''}{name}={value}")
        return f"Page {want}."
    pattern = _NEXT if how == "+1" else _BEFORE if how == "-1" else rf"(?:(?:go to )?page )?{how}"

    def there(elements) -> list[dict]:
        page = next((e for e in elements if e.get("role") == "document" and isinstance(e.get("y"), (int, float))), None)
        return [e for e in elements if e.get("role") in ("link", "button") and re.fullmatch(pattern, player._name(e), _I) and all(isinstance(e.get(k), (int, float)) for k in "xywh") and e["w"] >= 4 and (page is None or e["y"] >= page["y"])]

    listed = key not in ("", "wikipedia") or re.search(r"[?&/](?:page|p|q|s|query|search|k)[=/]", address, _I)
    if not (found := there(elements)) and listed and not session.state.get("ax_focus"):  # an article keeps its place
        from . import onscreen

        await player._press(b, "end")  # it stands under the list
        for _ in range(3):
            await asyncio.sleep(0.3)
            if found := there(await onscreen.look(session)):
                break
    if not found:
        return None
    await player._click(session, b, max(found, key=lambda e: e["y"]))  # below the list
    return "The next page." if how == "+1" else "The page before." if how == "-1" else f"Page {how}."


async def _wiki(lang: str, **ask) -> dict:
    """Wikipedia's own list, for the article in front. Nothing else is sent."""
    import httpx

    async with httpx.AsyncClient(timeout=6, headers={"User-Agent": "Apollo desktop assistant"}) as web:
        got = await web.get(f"https://{lang}.wikipedia.org/w/api.php", params={"format": "json", "formatversion": "2", **ask})
        got.raise_for_status()
        return got.json()


def _article(address: str) -> tuple[str, str]:
    lang = m[1] if (m := re.search(r"([a-z-]+)\.(?:m\.)?wikipedia\.org", address, _I)) else "en"
    return lang, unquote(_parts(address, "wikipedia")["title"])


async def _language(session, b, address: str, want: str) -> str:
    lang, title = _article(address)
    called = next(k for k, v in _LANGUAGES.items() if v == want).capitalize()
    if lang == want:
        return f"This is the {called} one already."
    try:
        pages = (await _wiki(lang, action="query", titles=title, prop="langlinks", lllang=want, redirects="1"))["query"]["pages"]
        other = pages[0]["langlinks"][0]["title"]
    except (KeyError, IndexError):
        raise InstantError(f"This article is not there in {called}.") from None
    except Exception as e:  # no network, another answer
        raise InstantError("Wikipedia did not answer.") from e
    await go(session, b, f"https://{want}.wikipedia.org/wiki/{quote(other.replace(' ', '_'), safe='/()_,:')}")
    return f"The same article in {called}."


async def _section(session, b, address: str, words: str) -> str | None:
    """A heading of the article by what it is about."""
    from . import onscreen

    lang, title = _article(address)
    try:
        heads = (await _wiki(lang, action="parse", page=title, prop="sections", redirects="1"))["parse"]["sections"]
    except Exception:
        return None
    named = [(onscreen.fit(words, re.sub(r"<[^>]+>", "", h["line"])), h) for h in heads]
    score, head = max(named, key=lambda n: n[0], default=(0, None))
    if score < 0.8:
        return None
    await go(session, b, f"{_root(address)}{urlsplit(_whole(address)).path}#{quote(head['anchor'])}", 0.2)
    return f"Here is “{re.sub(r'<[^>]+>', '', head['line'])}”."
