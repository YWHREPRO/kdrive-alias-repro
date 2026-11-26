#import <Foundation/Foundation.h>
#import <CoreFoundation/CoreFoundation.h>
#include <stdlib.h>
#include <stdio.h>

static CFURLRef url_from_string(const char *s) {
    CFStringRef str = CFStringCreateWithCString(NULL, s, kCFStringEncodingUTF8);
    CFURLRef url = CFURLCreateWithString(NULL, str, NULL);
    CFRelease(str);
    return url;
}

static int write_alias(const char *urlStr, const char *path) {
    CFURLRef url = url_from_string(urlStr);
    if (!url) { fprintf(stderr, "CFURLCreateWithString failed for %s\n", urlStr); return 2; }
    CFErrorRef err = NULL;
    CFDataRef bookmark = CFURLCreateBookmarkData(NULL, url, kCFURLBookmarkCreationSuitableForBookmarkFile, NULL, NULL, &err);
    CFRelease(url);
    if (!bookmark) {
        fprintf(stderr, "CFURLCreateBookmarkData failed: %s\n", err ? [[(__bridge NSError *)err description] UTF8String] : "nil");
        if (err) CFRelease(err);
        return 3;
    }
    printf("bookmark created for %s: %ld bytes\n", urlStr, (long)CFDataGetLength(bookmark));
    CFStringRef pstr = CFStringCreateWithCString(NULL, path, kCFStringEncodingUTF8);
    CFURLRef aliasUrl = CFURLCreateWithFileSystemPath(NULL, pstr, kCFURLPOSIXPathStyle, false);
    CFRelease(pstr);
    CFErrorRef werr = NULL;
    Boolean ok = CFURLWriteBookmarkDataToFile(bookmark, aliasUrl, kCFURLBookmarkCreationSuitableForBookmarkFile, &werr);
    printf("write alias %s: %s\n", path, ok ? "OK" : "FAILED");
    if (!ok && werr) printf("write error: %s\n", [[(__bridge NSError *)werr description] UTF8String]);
    if (werr) CFRelease(werr);
    CFRelease(aliasUrl);
    CFRelease(bookmark);
    return ok ? 0 : 4;
}

static int resolve_alias(const char *path, long opts) {
    CFStringRef pstr = CFStringCreateWithCString(NULL, path, kCFStringEncodingUTF8);
    CFURLRef aliasUrl = CFURLCreateWithFileSystemPath(NULL, pstr, kCFURLPOSIXPathStyle, false);
    CFRelease(pstr);
    CFErrorRef err = NULL;
    CFDataRef bookmark = CFURLCreateBookmarkDataFromFile(NULL, aliasUrl, &err);
    CFRelease(aliasUrl);
    if (!bookmark) {
        fprintf(stderr, "CFURLCreateBookmarkDataFromFile failed: %s\n", err ? [[(__bridge NSError *)err description] UTF8String] : "nil");
        if (err) CFRelease(err);
        return 3;
    }
    printf("alias %s: bookmark %ld bytes, resolving with opts=0x%lx\n", path, (long)CFDataGetLength(bookmark), opts);
    Boolean stale = false;
    CFErrorRef rerr = NULL;
    CFURLRef resolved = CFURLCreateByResolvingBookmarkData(NULL, bookmark, (CFURLBookmarkResolutionOptions)opts, NULL, NULL, &stale, &rerr);
    printf("resolve result: %s (stale=%d)\n", resolved ? [[(__bridge NSURL *)resolved absoluteString] UTF8String] : "nil", (int)stale);
    if (!resolved && rerr) printf("resolve error: %s\n", [[(__bridge NSError *)rerr description] UTF8String]);
    if (resolved) CFRelease(resolved);
    if (rerr) CFRelease(rerr);
    CFRelease(bookmark);
    return resolved ? 0 : 5;
}

static int direct_resolve(const char *urlStr, long opts) {
    CFURLRef url = url_from_string(urlStr);
    if (!url) { fprintf(stderr, "CFURLCreateWithString failed for %s\n", urlStr); return 2; }
    CFErrorRef err = NULL;
    CFDataRef bookmark = CFURLCreateBookmarkData(NULL, url, kCFURLBookmarkCreationSuitableForBookmarkFile, NULL, NULL, &err);
    CFRelease(url);
    if (!bookmark) {
        fprintf(stderr, "CFURLCreateBookmarkData failed: %s\n", err ? [[(__bridge NSError *)err description] UTF8String] : "nil");
        if (err) CFRelease(err);
        return 3;
    }
    printf("bookmark created for %s: %ld bytes, resolving with opts=0x%lx\n", urlStr, (long)CFDataGetLength(bookmark), opts);
    Boolean stale = false;
    CFErrorRef rerr = NULL;
    CFURLRef resolved = CFURLCreateByResolvingBookmarkData(NULL, bookmark, (CFURLBookmarkResolutionOptions)opts, NULL, NULL, &stale, &rerr);
    printf("resolve result: %s (stale=%d)\n", resolved ? [[(__bridge NSURL *)resolved absoluteString] UTF8String] : "nil", (int)stale);
    if (!resolved && rerr) printf("resolve error: %s\n", [[(__bridge NSError *)rerr description] UTF8String]);
    if (resolved) CFRelease(resolved);
    if (rerr) CFRelease(rerr);
    CFRelease(bookmark);
    return resolved ? 0 : 5;
}

int main(int argc, char **argv) {
    @autoreleasepool {
        if (argc < 2) {
            fprintf(stderr, "usage: %s write <url> <alias-path> | resolve <alias-path> <opts-hex> | direct <url> <opts-hex>\n", argv[0]);
            return 1;
        }
        if (strcmp(argv[1], "write") == 0 && argc == 4) return write_alias(argv[2], argv[3]);
        if (strcmp(argv[1], "resolve") == 0 && argc == 4) return resolve_alias(argv[2], strtol(argv[3], NULL, 0));
        if (strcmp(argv[1], "direct") == 0 && argc == 4) return direct_resolve(argv[2], strtol(argv[3], NULL, 0));
        fprintf(stderr, "bad arguments\n");
        return 1;
    }
}
