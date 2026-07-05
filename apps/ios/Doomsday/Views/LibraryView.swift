import SwiftUI
import DoomsdayCore

/// Personas → albums → tracks, all read from the bundled dataset (library-browse spec).
/// Views branch only on data they receive; catalog access lives in `LibraryStore` (INV-5).
struct LibraryView: View {
    @EnvironmentObject private var library: LibraryStore

    var body: some View {
        NavigationStack {
            VStack(spacing: 0) {
                ScreenTitle("Personas")
                List(library.artists, id: \.id) { artist in
                    NavigationLink { AlbumsView(artist: artist) } label: {
                        PersonaRow(artist: artist)
                    }
                    .listRowBackground(Theme.paper)
                    .listRowSeparatorTint(Theme.rule)
                    .accessibilityIdentifier("persona-\(artist.name)")
                }
                .listStyle(.plain)
                .scrollContentBackground(.hidden)
            }
            .doomBackground()
            .navigationBarTitleDisplayMode(.inline)
        }
        .tint(Theme.accent)
    }
}

private struct PersonaRow: View {
    let artist: Artist

    var body: some View {
        HStack(spacing: 14) {
            Image(systemName: artist.has_lyrics == 0 ? "waveform" : "theatermasks")
                .foregroundStyle(Theme.faint)
                .frame(width: 28)
            Text(artist.name).font(Theme.row).foregroundStyle(Theme.ink)
            Spacer()
        }
        .padding(.vertical, 4)
    }
}

struct AlbumsView: View {
    let artist: Artist
    @EnvironmentObject private var library: LibraryStore

    var body: some View {
        List(library.albums(of: artist), id: \.id) { album in
            NavigationLink { TracksView(album: album) } label: {
                AlbumRow(album: album)
            }
            .listRowBackground(Theme.paper)
                .listRowSeparatorTint(Theme.rule)
            .accessibilityIdentifier("album-\(album.title)")
        }
        .listStyle(.plain)
        .scrollContentBackground(.hidden)
        .doomBackground()
        .navigationTitle(artist.name)
        .navigationBarTitleDisplayMode(.inline)
    }
}

private struct AlbumRow: View {
    let album: Album

    var body: some View {
        HStack(spacing: 14) {
            Artwork(url: album.cover_url)
            VStack(alignment: .leading, spacing: 2) {
                Text(album.title).font(Theme.row).foregroundStyle(Theme.ink)
                if let year = album.year {
                    Text(String(year.int64Value)).font(.caption).foregroundStyle(Theme.faint)
                }
            }
            Spacer()
        }
        .padding(.vertical, 4)
    }
}

/// Album art streamed from Cover Art Archive. Artwork streaming is the one network path
/// the shell is allowed (INV-3); everything else is served offline from `doom.db`.
struct Artwork: View {
    let url: String?
    var side: CGFloat = 52

    var body: some View {
        AsyncImage(url: url.flatMap(URL.init(string:))) { image in
            image.resizable().scaledToFill()
        } placeholder: {
            Theme.card.overlay(
                Image(systemName: "theatermasks").foregroundStyle(Theme.faint))
        }
        .frame(width: side, height: side)
        .clipShape(RoundedRectangle(cornerRadius: 6))
    }
}
