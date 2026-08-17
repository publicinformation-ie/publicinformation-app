from django.conf import settings
from django.contrib.sitemaps import Sitemap
from django.http import HttpResponse
from django.shortcuts import render

from froide.frontpage.models import FeaturedRequest
from froide.helper.cache import cache_anonymous_page
from froide.practice.predicates import (
    exclude_practice_bodies,
    exclude_practice_requests,
)
from froide.publicbody.models import PublicBody

from ..decorators import allow_read_foirequest_authenticated
from ..foi_mail import package_foirequest
from ..models import FoiRequest
from ..pdf_generator import FoiRequestPDFGenerator


@cache_anonymous_page(15 * 60)
def index(request):
    recent_foi_requests = FoiRequest.published.by_last_update()[:4]
    featured = FeaturedRequest.objects.getFeatured()
    return render(
        request,
        "index.html",
        {
            "featured": featured,
            "recent_foi_requests": recent_foi_requests,
            # Ireland-specific: practice/simulation requests and the practice
            # body are not real activity and must not inflate the headline counts.
            # pbcount mirrors the public body directory (all confirmed bodies,
            # with or without a usable email) so it always matches the search.
            "foicount": exclude_practice_requests(
                FoiRequest.objects.get_send_foi_requests()
            ).count(),
            "pbcount": exclude_practice_bodies(
                PublicBody.objects.get_directory()
            ).count(),
        },
    )


@allow_read_foirequest_authenticated
def download_foirequest_zip(request, foirequest):
    response = HttpResponse(
        package_foirequest(foirequest), content_type="application/zip"
    )
    name = "%s-%s" % (
        foirequest.slug,
        foirequest.pk,
    )
    response["Content-Disposition"] = 'attachment; filename="%s.zip"' % name
    return response


@allow_read_foirequest_authenticated
def download_foirequest_pdf(request, foirequest):
    pdf_generator = FoiRequestPDFGenerator(foirequest)
    response = HttpResponse(
        pdf_generator.get_pdf_bytes(), content_type="application/pdf"
    )
    name = "%s-%s" % (
        foirequest.slug,
        foirequest.pk,
    )
    response["Content-Disposition"] = 'attachment; filename="%s.pdf"' % name
    return response


SITEMAP_PROTOCOL = "https" if settings.SITE_URL.startswith("https") else "http"


class FoiRequestSitemap(Sitemap):
    protocol = SITEMAP_PROTOCOL
    changefreq = "hourly"
    priority = 0.5

    def items(self):
        return FoiRequest.published.filter(same_as__isnull=True)

    def lastmod(self, obj):
        return obj.last_message
