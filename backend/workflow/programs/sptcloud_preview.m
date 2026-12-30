function sptcloud_preview(paramsFile, folder)
% Save the point spread function, the pupil and one example video as images and a video.
% Adapted from SPTnet, (C) 2025-2026 Cheng Bi, Purdue University. See NOTICE.
    [psfobj, sim] = sptcloud_parameters(paramsFile);
    sptcloud_seed(sim);
    psfobj.Xpos = 0;
    psfobj.Ypos = 0;
    psfobj.Zpos = 0;  % in focus
    psfobj.precomputeParam();
    psfobj.genPupil();
    psfobj.genPSF();
    psfobj.scalePSF('normal');
    psf = psfobj.ScaledPSFs ./ sum(psfobj.Pupil.mag(:)) .* ...
        unifrnd(sim.Photon_Range(1), sim.Photon_Range(2));
    background = unifrnd(sim.Bg_Range(1), sim.Bg_Range(2)) + ...
        unifrnd(sim.Perlin_Bg_Range(1), sim.Perlin_Bg_Range(2)) * perlin_noise(sim.Image_dims);
    noisy = poissrnd(psf + background);

    % The PSF fills only the middle of the image.
    crop = min(15, sim.Image_dims);
    r = floor(sim.Image_dims/2) + 1 + (-floor(crop/2):ceil(crop/2)-1);
    imwrite(uint8(scaled(psf(r, r))), fullfile(folder, 'psf_clean.png'));
    imwrite(uint8(scaled(noisy(r, r))), fullfile(folder, 'psf_noise.png'));
    imwrite(scaled(psfobj.Pupil.mag) + 1, jet(256), fullfile(folder, 'pupil_mag.png'));
    imwrite(scaled(psfobj.Pupil.phase) + 1, jet(256), fullfile(folder, 'pupil_phase.png'));

    video = scaled(sptcloud_video(psfobj, sim));
    writer = VideoWriter(fullfile(folder, 'preview_video.avi'), 'Grayscale AVI');
    writer.FrameRate = 10;
    open(writer);
    for t = 1:size(video, 3)
        writeVideo(writer, uint8(video(:, :, t)));
    end
    close(writer);
end

function values = scaled(values)
% Stretch to whole numbers from 0 to 255. A constant image gets the middle of the scale.
    values = double(values);
    low = min(values(:));
    high = max(values(:));
    if high > low
        values = round((values - low) / (high - low) * 255);
    else
        values(:) = 127;
    end
end
