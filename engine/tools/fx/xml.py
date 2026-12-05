# -*- coding: utf-8 -*-
"""The xmeml v4 (Final Cut Pro 7 XML) pieces of the effects export, ported from the mimo reference tools/export_premiere.py (kf_param, vclip, build_xml):
Basic Motion keyframes, Opacity keyframes, Time Remap (speed), clip items, transition items, the sequence. Plain strings; no library."""
from xml.sax.saxutils import escape


def esc(s):
    return escape(s or "", {'"': "&quot;"})


def rate(fps):
    return "<rate><timebase>%d</timebase><ntsc>FALSE</ntsc></rate>" % fps


def frames(sec, fps):
    return int(round(sec * fps))


def _effect(name, eid, params, cat="motion"):
    return ("<filter><effect><name>%s</name><effectid>%s</effectid><effectcategory>%s</effectcategory><effecttype>motion</effecttype><mediatype>video</mediatype>%s</effect></filter>"
            % (name, eid, cat, params))


def kf_param(pid, name, keys, vmin, vmax, fmt="%.3f"):
    """keys: [(frame, value)] relative to the clip start."""
    ks = "".join("<keyframe><when>%d</when><value>%s</value></keyframe>" % (w, fmt % v) for w, v in keys)
    return "<parameter><parameterid>%s</parameterid><name>%s</name><valuemin>%s</valuemin><valuemax>%s</valuemax>%s</parameter>" % (pid, name, vmin, vmax, ks)


def static_param(pid, name, value, vmin, vmax):
    return "<parameter><parameterid>%s</parameterid><name>%s</name><valuemin>%s</valuemin><valuemax>%s</valuemax><value>%.3f</value></parameter>" % (pid, name, vmin, vmax, value)


def basic_motion(scale=None, rotation=None, center=None, base=100.0):
    """Basic Motion filter. scale: [(frame, factor)] (factor 1 = the picture covers the frame; `base` = that cover size in percent); rotation: [(frame, degrees)];
    center: [(frame, horiz, vert)] as fractions of the frame. With no keys, only a static scale (when the picture is not the sequence size)."""
    p = ""
    if scale:
        p += kf_param("scale", "Scale", [(w, base * v) for w, v in scale], 0, 1000)
    elif base != 100.0:
        p += static_param("scale", "Scale", base, 0, 1000)
    if rotation:
        p += kf_param("rotation", "Rotation", rotation, -8640, 8640)
    if center:
        ks = "".join("<keyframe><when>%d</when><value><horiz>%.4f</horiz><vert>%.4f</vert></value></keyframe>" % (w, h, v) for w, h, v in center)
        p += "<parameter><parameterid>center</parameterid><name>Center</name>%s</parameter>" % ks
    return _effect("Basic Motion", "basic", p) if p else ""


def opacity(keys):
    """keys: [(frame, percent)]."""
    return _effect("Opacity", "opacity", kf_param("opacity", "opacity", keys, 0, 100, "%.1f"))


def time_remap(speed):
    """speed 1.0 = normal; 2.0 = twice as fast (written as percent, the way Premiere writes it)."""
    p = ("<parameter><parameterid>variablespeed</parameterid><name>variablespeed</name><valuemin>0</valuemin><valuemax>1</valuemax><value>0</value></parameter>"
         "<parameter><parameterid>speed</parameterid><name>speed</name><valuemin>-100000</valuemin><valuemax>100000</valuemax><value>%.3f</value></parameter>"
         "<parameter><parameterid>reverse</parameterid><name>reverse</name><value>FALSE</value></parameter>"
         "<parameter><parameterid>frameblending</parameterid><name>frameblending</name><value>FALSE</value></parameter>") % (speed * 100.0)
    return _effect("Time Remap", "timeremap", p)


def timecode(fps):
    return "<timecode>%s<string>00:00:00:00</string><frame>0</frame><displayformat>NDF</displayformat></timecode>" % rate(fps)


class Files:
    """Each file is written in full the first time a clip uses it, and as <file id="..."/> after that (ids are unique per file).
    Premiere drops moving-video clips on V2+ silently when a <file> has no <timecode> (00:00:00:00, frame 0, NDF)."""

    def __init__(self, fps):
        self.fps, self.seen = fps, set()

    def ref(self, fid, name, pathurl, dur, w=1920, h=1080, audio=False):
        if fid in self.seen:
            return '<file id="%s"/>' % fid
        self.seen.add(fid)
        media = ("<audio><samplecharacteristics><depth>16</depth><samplerate>48000</samplerate></samplecharacteristics><channelcount>1</channelcount></audio>" if audio else
                 "<video><samplecharacteristics>%s<width>%d</width><height>%d</height><anamorphic>FALSE</anamorphic><pixelaspectratio>square</pixelaspectratio></samplecharacteristics></video>" % (rate(self.fps), w, h))
        return '<file id="%s"><name>%s</name><pathurl>%s</pathurl>%s<duration>%d</duration>%s<media>%s</media></file>' % (fid, esc(name), pathurl, rate(self.fps), dur, timecode(self.fps), media)


def clipitem(cid, name, fid, file_xml, start, end, in_, out, dur_file, fps, filters="", still=False, alpha=False, audio=False):
    """Every clipitem carries <masterclipid> and <enabled>TRUE</enabled>; clips with alpha (.mov 4444, .png) carry <alphatype>straight</alphatype>."""
    return ('<clipitem id="%s"><masterclipid>masterclip-%s</masterclipid><name>%s</name><enabled>TRUE</enabled><duration>%d</duration>%s<start>%d</start><end>%d</end><in>%d</in><out>%d</out>%s%s%s%s%s</clipitem>'
            % (cid, fid, esc(name), dur_file, rate(fps), start, end, in_, out, "<stillframe>TRUE</stillframe>" if still else "", "<alphatype>straight</alphatype>" if alpha else "",
               "" if audio else "<pixelaspectratio>square</pixelaspectratio>", file_xml, filters))


def transitionitem(start, end, name="Cross Dissolve"):
    return ("<transitionitem><start>%d</start><end>%d</end><alignment>center</alignment><effect><name>%s</name><effectid>%s</effectid><effectcategory>Dissolve</effectcategory>"
            "<effecttype>transition</effecttype><mediatype>video</mediatype><wipecode>0</wipecode><wipeaccuracy>100</wipeaccuracy><startratio>0</startratio><endratio>1</endratio>"
            "<reverse>FALSE</reverse></effect></transitionitem>" % (start, end, name, name))


def sequence(name, total, fps, size, video_tracks, audio_tracks, markers):
    """The whole document. video_tracks: list of lists of clipitem / transitionitem strings (bottom track first); audio_tracks: list of lists of clipitem strings."""
    w, h = size
    out = ['<?xml version="1.0" encoding="UTF-8"?>', "<!DOCTYPE xmeml>", '<xmeml version="4">', '<sequence id="sequence-1">', "<name>%s</name>" % esc(name), "<duration>%d</duration>" % total, rate(fps),
           "<timecode>%s<string>00:00:00:00</string><frame>0</frame><displayformat>NDF</displayformat></timecode>" % rate(fps), "<media>", "<video>",
           "<format><samplecharacteristics>%s<width>%d</width><height>%d</height><anamorphic>FALSE</anamorphic><pixelaspectratio>square</pixelaspectratio><fielddominance>none</fielddominance></samplecharacteristics></format>" % (rate(fps), w, h)]
    for trk in video_tracks:
        out += ["<track>"] + trk + ["<enabled>TRUE</enabled><locked>FALSE</locked></track>"]
    out += ["</video>", "<audio>", "<numOutputChannels>2</numOutputChannels>", "<format><samplecharacteristics><depth>16</depth><samplerate>44100</samplerate></samplecharacteristics></format>"]
    for trk in audio_tracks:
        out += ['<track currentExplodedTrackIndex="0" totalExplodedTrackCount="1" premiereTrackType="Mono">'] + trk + ["<enabled>TRUE</enabled><locked>FALSE</locked></track>"]
    out += ["</audio>", "</media>"] + markers + ["</sequence>", "</xmeml>"]
    return "\n".join(out) + "\n"
