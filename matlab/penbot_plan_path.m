function pathMatrix = penbot_plan_path(inputJsonPath, outputJsonPath)
% يولّد مصفوفة مسارات [X_mm, Y_mm, Pen_State]
% يدعم النصوص مع حجم الخط (font_size) وشكله (font_style) ومنع انقسام الكلمات بين سطرين،
% ويحسّن استخراج خطوط المحاور والأعمدة في المخططات الهندسية.

    rawText = fileread(inputJsonPath);
    req = jsondecode(rawText);

    mode = string(req.mode);
    pathMatrix = [];

    if mode == "text"
        txt = upper(strtrim(char(string(req.text))));
        if isempty(txt)
            txt = 'A4';
        end

        fontSizeMm = 18.0;
        if isfield(req, 'font_size') && ~isempty(req.font_size)
            fontSizeMm = max(8.0, min(42.0, double(req.font_size)));
        end

        fontStyle = "Standard";
        if isfield(req, 'font_style') && ~isempty(req.font_style)
            fontStyle = string(req.font_style);
        end

        charH = fontSizeMm;
        widthFactor = 0.56;
        slantFactor = 0.0;
        if fontStyle == "Wide"
            widthFactor = 0.76;
        elseif fontStyle == "Condensed"
            widthFactor = 0.42;
        elseif fontStyle == "Italic"
            slantFactor = 0.22;
        elseif fontStyle == "BoldItalic"
            widthFactor = 0.64;
            slantFactor = 0.22;
        end

        charW = charH * widthFactor;
        gap = max(2.5, charW * 0.35);
        spaceW = charW * 0.75;
        lineStep = max(18.0, charH * 1.65);

        startX = 20.0;
        maxRightX = 192.0;
        maxBottomY = 275.0;

        cursorX = startX;
        cursorY = 65.0;

        tokens = regexp(txt, '\S+|\s+', 'match');
        totalCharsDrawn = 0;
        maxTotalChars = 48;
        stopAll = false;

        for t = 1:numel(tokens)
            if stopAll
                break;
            end
            tok = tokens{t};

            if all(isspace(tok))
                if cursorX > startX
                    if cursorX + spaceW > maxRightX
                        cursorX = startX;
                        cursorY = cursorY + lineStep;
                        if cursorY + charH > maxBottomY
                            break;
                        end
                    else
                        cursorX = cursorX + spaceW;
                    end
                end
                continue;
            end

            wordChars = numel(tok);
            wordWidth = wordChars * charW + max(0, wordChars - 1) * gap;
            lineAvailableWidth = maxRightX - startX;

            if (cursorX > startX) && (wordWidth <= lineAvailableWidth) && ((cursorX + wordWidth) > maxRightX)
                cursorX = startX;
                cursorY = cursorY + lineStep;
            end

            if cursorY + charH > maxBottomY
                break;
            end

            for c = 1:wordChars
                totalCharsDrawn = totalCharsDrawn + 1;
                if totalCharsDrawn > maxTotalChars
                    stopAll = true;
                    break;
                end

                if cursorX + charW > maxRightX
                    cursorX = startX;
                    cursorY = cursorY + lineStep;
                    if cursorY + charH > maxBottomY
                        stopAll = true;
                        break;
                    end
                end

                ch = tok(c);
                glyph = get_char_strokes(ch, cursorX, cursorY, charW, charH);
                if ~isempty(glyph) && abs(slantFactor) > 0
                    normY = (glyph(:, 2) - cursorY) / max(1.0, charH);
                    glyph(:, 1) = glyph(:, 1) + (1.0 - normY) * charH * slantFactor;
                end

                if ~isempty(glyph)
                    pathMatrix = [pathMatrix; glyph]; %#ok<AGROW>
                end
                cursorX = cursorX + charW + gap;
            end
        end

    elseif mode == "image"
        imgPath = char(string(req.image_path));
        if isfile(imgPath)
            img = double(imread(imgPath));
            if size(img, 3) == 3
                gray = 0.299 * img(:, :, 1) + 0.587 * img(:, :, 2) + 0.114 * img(:, :, 3);
            else
                gray = img;
            end

            [rawH, rawW] = size(gray);
            cropY1 = max(1, round(rawH * 0.03));
            cropY2 = min(rawH, round(rawH * 0.97));
            cropX1 = max(1, round(rawW * 0.03));
            cropX2 = min(rawW, round(rawW * 0.97));
            gray = gray(cropY1:cropY2, cropX1:cropX2);

            [origH, origW] = size(gray);

            aspect = origW / max(1, origH);
            maxBoxW = 180.0;
            maxBoxH = 235.0;
            if (maxBoxW / maxBoxH) > aspect
                targetH = maxBoxH;
                targetW = targetH * aspect;
            else
                targetW = maxBoxW;
                targetH = targetW / aspect;
            end
            offsetX = (210.0 - targetW) * 0.5;
            offsetY = 30.0 + (245.0 - targetH) * 0.5;

            gridW = 240;
            gridH = max(40, round(gridW / aspect));
            rGrid = round(linspace(1, origH, gridH));
            cGrid = round(linspace(1, origW, gridW));
            graySmall = gray(rGrid, cGrid);

            % إبراز الخطوط الهندسية والمحاور والأعمدة باستخدام تدرج الحواف والشدة
            [gx, gy] = gradient(graySmall);
            gradMag = hypot(gx, gy);
            gradNorm = gradMag / max(eps, max(gradMag(:)));

            % دمج شدة الخط الداكن مع حواف التدرج لإظهار المحاور والأعمدة بوضوح
            darkness = (max(graySmall(:)) - graySmall) / max(eps, max(graySmall(:)) - min(graySmall(:)));
            workField = 0.65 * gradNorm + 0.35 * darkness;

            smoothKernel = [1 2 1; 2 4 2; 1 2 1] / 16.0;
            workSmooth = conv2(workField, smoothKernel, 'same');

            pLow = prctile_simple(workSmooth(:), 55);
            pHigh = prctile_simple(workSmooth(:), 95);
            if pHigh <= pLow
                pHigh = pLow + 0.1;
            end
            levels = linspace(pLow + 0.25 * (pHigh - pLow), pLow + 0.78 * (pHigh - pLow), 3);

            contoursList = {};
            for lvIdx = 1:numel(levels)
                lv = levels(lvIdx);
                C = contourc(workSmooth, [lv lv]);

                idx = 1;
                totalCols = size(C, 2);
                while idx < totalCols
                    nVerts = C(2, idx);
                    if idx + nVerts <= totalCols && nVerts >= 6
                        ptsXY = C(:, idx+1 : idx+nVerts);
                        inBounds = all(ptsXY(1, :) > 2 & ptsXY(1, :) < (gridW - 1) & ...
                                       ptsXY(2, :) > 2 & ptsXY(2, :) < (gridH - 1));
                        if inBounds
                            contoursList{end+1} = ptsXY; %#ok<AGROW>
                        end
                    end
                    idx = idx + nVerts + 1;
                end
            end

            if ~isempty(contoursList)
                lengths = cellfun(@(m) size(m, 2), contoursList);
                [~, order] = sort(lengths, 'descend');
                contoursList = contoursList(order(1:min(numel(order), 320)));

                nC = numel(contoursList);
                used = false(nC, 1);
                curPos = [1, 1];

                for stepIdx = 1:nC
                    bestC = -1;
                    bestD = inf;
                    for j = 1:nC
                        if ~used(j)
                            pStart = contoursList{j}(:, 1)';
                            d = hypot(pStart(1) - curPos(1), pStart(2) - curPos(2));
                            if d < bestD
                                bestD = d;
                                bestC = j;
                            end
                        end
                    end
                    if bestC == -1
                        break;
                    end
                    used(bestC) = true;
                    poly = contoursList{bestC};

                    keepStep = max(1, floor(size(poly, 2) / 140));
                    selCols = 1:keepStep:size(poly, 2);
                    if selCols(end) ~= size(poly, 2)
                        selCols(end+1) = size(poly, 2); %#ok<AGROW>
                    end
                    polySub = poly(:, selCols);

                    xMm = offsetX + ((polySub(1, :) - 1) / max(1, gridW - 1)) * targetW;
                    yMm = offsetY + ((polySub(2, :) - 1) / max(1, gridH - 1)) * targetH;

                    nSeg = numel(xMm);
                    segMat = [xMm(:), yMm(:), ones(nSeg, 1)];
                    segMat(1, 3) = 0;
                    pathMatrix = [pathMatrix; segMat]; %#ok<AGROW>

                    curPos = polySub(:, end)';
                end
            end
        end
    end

    if isempty(pathMatrix)
        pathMatrix = [
            40.0,  90.0, 0;
            170.0, 90.0, 1
        ];
    end

    assignin('base', 'penbot_path_matrix', pathMatrix);
    clc;
    fprintf('=== PenBot A4 Path Matrix ===\n');
    fprintf('Total Points (Rows): %d | Columns: [X_mm, Y_mm, Pen_State]\n\n', size(pathMatrix, 1));
    disp(pathMatrix(1:min(size(pathMatrix, 1), 30), :));
    if size(pathMatrix, 1) > 30
        fprintf('... (Showing first 30 rows out of %d)\n', size(pathMatrix, 1));
    end

    fig = figure('Name', 'PenBot A4 - Path Preview', 'NumberTitle', 'off');
    clf(fig);
    hold on; grid on; axis equal;
    set(gca, 'YDir', 'reverse');
    xlim([0 210]); ylim([0 297]);
    xlabel('X (mm)'); ylabel('Y (mm)');
    title('PenBot A4 Path Preview');

    for r = 2:size(pathMatrix, 1)
        x1 = pathMatrix(r-1, 1); y1 = pathMatrix(r-1, 2);
        x2 = pathMatrix(r, 1);   y2 = pathMatrix(r, 2);
        if pathMatrix(r, 3) == 1
            plot([x1, x2], [y1, y2], 'k-', 'LineWidth', 1.3);
        end
    end
    hold off;

    outStruct = struct();
    outStruct.status = "ok";
    outStruct.rows = size(pathMatrix, 1);
    outStruct.cols = size(pathMatrix, 2);
    outStruct.matrix = pathMatrix;

    jsonStr = jsonencode(outStruct);
    fid = fopen(outputJsonPath, 'w');
    fwrite(fid, jsonStr, 'char');
    fclose(fid);
end

function val = prctile_simple(vec, p)
    s = sort(vec(:));
    n = numel(s);
    idx = max(1, min(n, round((p / 100.0) * n)));
    val = s(idx);
end

function segs = get_char_strokes(ch, x, y, w, h)
    segs = [];
    switch ch
        case 'A'
            segs = [x, y+h, 0; x+0.5*w, y, 1; x+w, y+h, 1; x+0.2*w, y+0.6*h, 0; x+0.8*w, y+0.6*h, 1];
        case 'B'
            segs = [x, y, 0; x, y+h, 1; x+0.8*w, y+h, 1; x+w, y+0.75*h, 1; x+0.7*w, y+0.5*h, 1; x, y+0.5*h, 1; x+0.8*w, y+0.5*h, 0; x+w, y+0.25*h, 1; x+0.8*w, y, 1; x, y, 1];
        case 'C'
            segs = [x+w, y+0.2*h, 0; x+0.6*w, y, 1; x+0.1*w, y, 1; x, y+0.5*h, 1; x+0.1*w, y+h, 1; x+0.6*w, y+h, 1; x+w, y+0.8*h, 1];
        case 'D'
            segs = [x, y, 0; x, y+h, 1; x+0.7*w, y+h, 1; x+w, y+0.5*h, 1; x+0.7*w, y, 1; x, y, 1];
        case 'E'
            segs = [x+w, y, 0; x, y, 1; x, y+h, 1; x+w, y+h, 1; x, y+0.5*h, 0; x+0.7*w, y+0.5*h, 1];
        case 'F'
            segs = [x+w, y, 0; x, y, 1; x, y+h, 1; x, y+0.5*h, 0; x+0.7*w, y+0.5*h, 1];
        case 'G'
            segs = [x+w, y+0.2*h, 0; x+0.5*w, y, 1; x, y+0.5*h, 1; x+0.5*w, y+h, 1; x+w, y+h, 1; x+w, y+0.55*h, 1; x+0.5*w, y+0.55*h, 1];
        case 'H'
            segs = [x, y, 0; x, y+h, 1; x, y+0.5*h, 0; x+w, y+0.5*h, 1; x+w, y, 0; x+w, y+h, 1];
        case 'I'
            segs = [x+0.5*w, y, 0; x+0.5*w, y+h, 1];
        case 'L'
            segs = [x, y, 0; x, y+h, 1; x+w, y+h, 1];
        case 'M'
            segs = [x, y+h, 0; x, y, 1; x+0.5*w, y+0.5*h, 1; x+w, y, 1; x+w, y+h, 1];
        case 'N'
            segs = [x, y+h, 0; x, y, 1; x+w, y+h, 1; x+w, y, 1];
        case 'O'
            segs = [x+0.5*w, y, 0; x, y+0.5*h, 1; x+0.5*w, y+h, 1; x+w, y+0.5*h, 1; x+0.5*w, y, 1];
        case 'P'
            segs = [x, y+h, 0; x, y, 1; x+w, y, 1; x+w, y+0.5*h, 1; x, y+0.5*h, 1];
        case 'R'
            segs = [x, y+h, 0; x, y, 1; x+w, y, 1; x+w, y+0.5*h, 1; x, y+0.5*h, 1; x+w, y+h, 1];
        case 'S'
            segs = [x+w, y+0.1*h, 0; x+0.2*w, y, 1; x, y+0.25*h, 1; x+w, y+0.75*h, 1; x+0.8*w, y+h, 1; x, y+0.9*h, 1];
        case 'T'
            segs = [x, y, 0; x+w, y, 1; x+0.5*w, y, 0; x+0.5*w, y+h, 1];
        case 'U'
            segs = [x, y, 0; x, y+h, 1; x+w, y+h, 1; x+w, y, 1];
        case 'V'
            segs = [x, y, 0; x+0.5*w, y+h, 1; x+w, y, 1];
        case 'W'
            segs = [x, y, 0; x+0.25*w, y+h, 1; x+0.5*w, y+0.5*h, 1; x+0.75*w, y+h, 1; x+w, y, 1];
        case 'X'
            segs = [x, y, 0; x+w, y+h, 1; x+w, y, 0; x, y+h, 1];
        case 'Y'
            segs = [x, y, 0; x+0.5*w, y+0.5*h, 1; x+w, y, 1; x+0.5*w, y+0.5*h, 0; x+0.5*w, y+h, 1];
        case 'Z'
            segs = [x, y, 0; x+w, y, 1; x, y+h, 1; x+w, y+h, 1];
        case '0'
            segs = [x+0.5*w, y, 0; x, y+0.5*h, 1; x+0.5*w, y+h, 1; x+w, y+0.5*h, 1; x+0.5*w, y, 1];
        case '1'
            segs = [x+0.5*w, y, 0; x+0.5*w, y+h, 1];
        case '2'
            segs = [x, y+0.2*h, 0; x+0.5*w, y, 1; x+w, y+0.2*h, 1; x, y+h, 1; x+w, y+h, 1];
        case '3'
            segs = [x, y, 0; x+w, y, 1; x+0.5*w, y+0.5*h, 1; x+w, y+0.5*h, 1; x+w, y+h, 1; x, y+h, 1];
        case '4'
            segs = [x+0.75*w, y+h, 0; x+0.75*w, y, 1; x, y+0.65*h, 1; x+w, y+0.65*h, 1];
        case '7'
            segs = [x, y, 0; x+w, y, 1; x+0.35*w, y+h, 1];
        case '-'
            segs = [x+0.15*w, y+0.5*h, 0; x+0.85*w, y+0.5*h, 1];
        otherwise
            segs = [];
    end
end